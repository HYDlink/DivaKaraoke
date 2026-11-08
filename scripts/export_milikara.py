#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""回收完整原版结果，生成来源保真的 v5 独立游戏候选。"""
from collections import Counter
from pathlib import Path
import shutil
import sys

import character_timing_format as fmt
from export_audio_plan_b_preview import compile_row
from milikara_bridge import ROOT, WORK, digest, export, read, save


# 单元参数：完整原版 UnitTiming，人工和后处理不得冒充原始 CTC。
def basis(unit: dict) -> str:
    """按实际来源优先级分类，未知修正直接拒绝。"""
    if unit.get("manual"):
        return "milikara_manual"
    if unit.get("tail"):
        return "milikara_tail"
    flags = unit.get("flags", [])
    if any("proxy" in f or "mouth" in f for f in flags):
        raise ValueError("旧口型代理不能标为原版声学来源")
    if any("held" in f for f in flags):
        return "milikara_held"
    if (unit["start_ms"], unit["end_ms"]) != (unit["model_start_ms"], unit["model_end_ms"]):
        raise ValueError("最终时刻不同于模型，但没有人工、长音或尾音来源")
    return "milikara_ctc"


# 完整对齐参数：仅接纳锁定模型真实运行结果，不信任未知导入的来源声明。
def validate_result(alignment: dict) -> None:
    """核对模型、算法和导入身份，旧算法结果不能通过改标签进入v5。"""
    lock = read(ROOT / "artifacts/audio-character-timing/models/model-lock.json")
    backend = alignment["backend"]
    if (backend["name"] != "mms-ja" or backend["model_revision"] != lock["revision"]
            or Path(backend["model_id"]).resolve() != Path(lock["snapshot"]).resolve()):
        raise ValueError("结果不属于已冻结原版声学模型")
    if alignment["stats"].get("algorithm") != "kara-align-decoder/4" or alignment["stats"].get("imported"):
        raise ValueError("未知算法或外部导入结果需独立来源核查，不自动回写")


# 完整桥接行、完整结果、当前歌词行参数，不依赖文本匹配重复句。
def compile_line(mapping: dict, alignment: dict, current: dict) -> dict:
    """验证 ID、读音和来源消费后复用正文/Ruby几何编译，保留最终来源标签。"""
    if not mapping["segments"]:
        raise ValueError("没有完整可信来源读音，保留整句回退")
    source_units, segments, times = [], [], []
    current_segments = {s["id"]: s for s in current["segments"]}
    result_units = {u["unit_id"]: u for u in alignment["units"] if u["line_id"] == mapping["line_id"]}
    expected_ids = [uid for segment in mapping["segments"] for uid in segment["unit_ids"]]
    if set(result_units) != set(expected_ids) or len(result_units) != len(expected_ids):
        raise ValueError("结果单元与显式消费映射不一致")
    for segment, original in zip(mapping["segments"], mapping["source_audit"]["alignment"]["segments"], strict=True):
        now = current_segments[segment["segment_id"]]
        if now["surface"] != original["text"] or [u["id"] for u in now["units"]] != segment["unit_ids"]:
            raise ValueError("网页分组发生变化，需重建来源映射后再回写")
        begin = len(source_units)
        for uid, expected in zip(segment["unit_ids"], segment["source_units"], strict=True):
            unit = result_units[uid]
            now_unit = next(u for u in now["units"] if u["id"] == uid)
            if unit["segment_id"] != segment["segment_id"] or unit["reading"] != expected["kana"] or now_unit["reading"] != expected["kana"]:
                raise ValueError("网页读音已修改，原可信唱法不能直接覆盖为新唱法")
            if unit["status"] != "ok" or not isinstance(unit["start_ms"], int) or not isinstance(unit["end_ms"], int):
                raise ValueError("单元失败或没有真实时间")
            kind = basis(unit)
            source_units.append(expected)
            times.append({**expected, "start_ms": unit["start_ms"], "end_ms": unit["end_ms"], "basis": kind})
        segments.append({"text": original["text"], "start": segment["utf16_start"],
                         "length": segment["utf16_end"] - segment["utf16_start"], "kind": original["kind"],
                         "first_unit": begin, "last_unit": len(source_units)})
    item = {"romaji": mapping["source_audit"]["romaji"], "reading_units": source_units,
            "reading_segments": segments, "ruby_spans": mapping["source_audit"]["spans"]}
    row = {"line": mapping["runtime_line"], "text": mapping["text"],
           "start_ms": mapping["display_start_ms"], "end_ms": mapping["display_end_ms"]}
    compiled = compile_row(row, item, {"kana_units": times, "nominal_frame_stride_ms": alignment["stats"].get("frame_ms", 20)})
    for record in [step for span in compiled["spans"] for step in span["steps"]] + compiled["rubies"]:
        kinds = {u["basis"] for u in times if u["start_ms"] >= record["start_ms"] and u["end_ms"] <= record["end_ms"]}
        if not kinds:
            raise ValueError("编译跨度没有对应的完整来源单元")
        record["basis"] = next(iter(kinds)) if len(kinds) == 1 else "milikara_mixed"
    compiled["source_units"] = [result_units[uid] for uid in expected_ids]
    return compiled


# 歌曲编号、快照目录和独立输出目录参数；输出成套SRT/Ruby/歌手及v5。
def convert(pv: int, snapshot: Path, output: Path) -> dict:
    """结构性冲突拒绝整曲；不可表示的单行明确回退，不伪造时间。"""
    state = read(snapshot / "bridge.json")
    alignment = read(snapshot / "alignment.json")
    project = read(snapshot / "project.json")
    validate_result(alignment)
    if alignment.get("stale"):
        raise ValueError("结果已过期，不可回写")
    if alignment["id"] != read(snapshot / "audit.json")["result_id"]:
        raise ValueError("导出结果身份不一致")
    if any(digest(Path(p)) != h for p, h in state["inputs"].items()):
        raise ValueError("原缓存已变化，不能使用旧映射回写")
    current = project["lyrics"]["lines"]
    if [(ln["id"], ln["text"]) for ln in current] != [(ln["line_id"], ln["text"]) for ln in state["lines"]]:
        raise ValueError("正文或行结构变化，需要显式重建映射")
    if alignment["snapshot"]["audio_sha256"] not in {a["sha256"] for a in state["audio"].values()}:
        raise ValueError("结果音频不属于桥接输入")
    prefix = f"PV{pv:03d}"
    sources = {Path(p).name: Path(p) for p in state["inputs"]}
    document = {"schema_version": 5, "pv_id": pv, "srt_sha256": digest(sources[prefix + ".srt"]),
                "ruby_sha256": digest(sources[prefix + ".ruby.tsv"]), "lines": []}
    audit = []
    for mapping, now in zip(state["lines"], current, strict=True):
        try:
            compiled = compile_line(mapping, alignment, now)
            reason = "完整来源可表示；声音精度未验收"
        except (KeyError, ValueError) as error:
            compiled = {"line": mapping["runtime_line"], "text": mapping["text"], "start_ms": mapping["display_start_ms"],
                        "end_ms": mapping["display_end_ms"], "mode": "fallback", "spans": [], "rubies": []}
            reason = str(error)
        document["lines"].append(compiled)
        audit.append({"line": mapping["runtime_line"], "mode": compiled["mode"], "reason": reason})
    output.mkdir(parents=True, exist_ok=True)
    for suffix in (".srt", ".ruby.tsv", ".json", ".ruby.audit.json"):
        shutil.copy2(sources[prefix + suffix], output / (prefix + suffix))
    singer = sources[prefix + ".srt"].with_suffix(".singers.tsv")
    if singer.exists():
        shutil.copy2(singer, output / singer.name)
    text = fmt.serialize(document)
    (output / (prefix + ".timing.tsv")).write_text(text, encoding="utf-8")
    counts = Counter(step["basis"] for row in document["lines"] for span in row["spans"] for step in span["steps"])
    result = {"pv_id": pv, "result_id": alignment["id"], "snapshot": str(snapshot.resolve()), "lines": audit,
              "total_lines": len(audit), "candidate_lines": sum(r["mode"] == "timed" for r in audit),
              "basis_steps": dict(counts), "production_verified": False, "precision_verified_lines": 0,
              "runtime": document, "sha256": digest(output / (prefix + ".timing.tsv"))}
    save(output / (prefix + ".milikara.audit.json"), result)
    print(f"歌曲 PV{pv:03d} 已转换：{result['candidate_lines']}/{len(audit)} 行候选；精度尚未验收。")
    return result


def main() -> int:
    """从服务回收明确结果并转到独立候选目录。"""
    from export_lyrics import ChineseArgumentParser
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = ChineseArgumentParser(description="导出 MiliKara 来源保真游戏候选")
    # 歌曲编号参数：只处理已导入的代表曲。
    parser.add_argument("--pv", type=int, required=True, help="歌曲编号")
    # 输入结果参数：可指定已有完整快照，避免改变活跃结果。
    parser.add_argument("--snapshot", type=Path, help="完整快照目录")
    # 输出结果文件目录参数：不得覆盖旧A/B或部署缓存。
    parser.add_argument("--output", type=Path, default=WORK / "candidate/cache", help="独立候选输出目录")
    args = parser.parse_args()
    snapshot = args.snapshot or Path(export(args.pv)["snapshot"])
    convert(args.pv, snapshot, args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
