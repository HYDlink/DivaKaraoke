#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用相邻两句完整读音诊断口型跨行归属，仅输出证据，不改字幕或游戏数据。"""
import json
from pathlib import Path
import sys

import build_character_timeline as generator
import build_singer_timeline as source
import mouth_event_model
from export_lyrics import ChineseArgumentParser


def row_units(row: dict) -> list[dict]:
    """读取已有可追溯读音，拒绝未知发音或不足以辨别的短句。"""
    alignment = row.get("alignment", {})
    if alignment.get("status") != "aligned":
        return []
    units = []
    try:
        for segment in alignment["segments"]:
            choice = generator.unique_reading_choice(segment)
            units.extend(generator.segment_units(segment, choice))
    except ValueError:
        return []
    vowels = [u["vowel"] for u in units if u["vowel"] is not None]
    return units if len(vowels) >= 8 and len(set(vowels)) >= 3 else []


def audit(cache: Path, output: Path) -> dict:
    """联合消费两句全部正常音节，报告唯一行间切分与现行字幕硬切的差异。"""
    model = json.loads((cache / "mouth-profiles.json").read_text(encoding="utf-8-sig"))
    manifest = json.loads((cache / "export-manifest.json").read_text(encoding="utf-8-sig"))
    cases, conflicts, checked = [], [], 0
    for entry in manifest["entries"]:
        pv_id = entry["pv_id"]
        path = cache / f"PV{pv_id:03d}.json"
        timeline = json.loads(path.read_text(encoding="utf-8-sig"))
        reading = json.loads(path.with_suffix(".ruby.audit.json").read_text(encoding="utf-8-sig"))
        timings = json.loads(path.with_suffix(".timing.audit.json").read_text(encoding="utf-8-sig"))
        reading_rows = {r["runtime_index"]: r for r in reading["rows"] if r.get("runtime_index")}
        profile = {**generator.PROFILE, **{int(k): v for k, v in model["mapping"].items()},
                   **{int(k): v for k, v in model.get("per_pv_mapping", {}).get(str(pv_id), {}).items()}}
        commands, _, _ = source.read_commands(Path(timeline["source"]["dsc"]), Path(timeline["source"]["opcode_db"]))
        if any(c["name"] in {"EDIT_MOUTH", "EDIT_MOUTH_ANIM"} for c in commands):
            continue
        original = [c for c in commands if c["name"] == "MOUTH_ANIM"]
        normalized, _ = mouth_event_model.normalize_updates(original)
        rows = generator.read_srt_binding(path, timeline)
        units = [row_units(reading_rows[i]) for i in range(1, len(rows) + 1)]
        for i, (first, second) in enumerate(zip(rows, rows[1:])):
            if not units[i] or not units[i + 1]:
                continue
            if all(timings["runtime"]["lines"][j]["mode"] == "timed" for j in (i, i + 1)):
                continue
            end = rows[i + 2]["raw_time"] if i + 2 < len(rows) else second["end_ms"] * 100
            checked += 1
            solutions = {}
            for variant, events in (("原始事件", original), ("连续参数候选", normalized)):
                local = [e for e in events if first["raw_time"] <= e["raw_time"] < end]
                for slot in sorted({e["params"][0] for e in local}):
                    track = [e for e in local if e["params"][0] == slot and e["params"][2] not in {8, 28}]
                    if not track or any(e["branch"] != 0 or e["params"][2] not in profile for e in track):
                        continue
                    actual = "".join(profile[e["params"][2]] for e in track)
                    boundaries = generator.optional_mouth_alignment(units[i] + units[i + 1], actual)
                    if boundaries is None:
                        boundaries = generator.optional_mouth_alignment(units[i] + units[i + 1], actual, True)
                    if boundaries is None:
                        continue
                    cuts = boundaries[len(units[i])]
                    if len(cuts) != 1 or not 0 < cuts[0] < len(track):
                        continue
                    cut = cuts[0]
                    hard_cut = sum(e["raw_time"] < second["raw_time"] for e in track)
                    if cut == hard_cut:
                        continue
                    key = (slot, track[cut - 1]["index"], track[cut]["index"])
                    solutions[key] = {"角色槽": slot, "事件表示": variant, "原硬切事件数": hard_cut,
                                      "联合切分事件数": cut, "移动事件数": cut - hard_cut,
                                      "下一句起始事件": track[cut]["index"],
                                      "下一句起始原时刻": track[cut]["raw_time"],
                                      "相对下一句字幕毫秒": (track[cut]["raw_time"] - second["raw_time"]) / 100,
                                      "完整读音元音": "".join(u["vowel"] or "_" for u in units[i] + units[i + 1]),
                                      "全部口型类别": actual}
            item = {"曲目": pv_id, "前句": i + 1, "后句": i + 2,
                    "前句正文": first["text"], "后句正文": second["text"], "候选": list(solutions.values())}
            if len(solutions) == 1:
                cases.append(item)
            elif solutions:
                conflicts.append(item)
    document = {"检查句对": checked, "唯一跨行候选": cases, "多轨或多表示冲突": conflicts,
                "限制": "仅为相邻两句完整序列的条件唯一候选；不测声音，不自动改变口型归属、字幕窗或发布协议"}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"跨行诊断完成：检查{checked}对，唯一跨行候选{len(cases)}对，冲突{len(conflicts)}对；尚未应用。")
    return document


def main() -> int:
    """执行只读曲库诊断并保存原始事件切分证据。"""
    sys.stdout.reconfigure(encoding="utf-8")
    parser = ChineseArgumentParser(description="诊断相邻歌词的口型硬切问题。", add_help=False)
    parser.add_argument("-h", "--help", action="help", help="显示帮助")
    # 缓存目录参数：已有歌词、Ruby、DSC引用与候选模型。
    parser.add_argument("--cache-dir", type=Path, required=True, help="已生成字级旁路的缓存目录")
    # 输出结果文件参数：保存唯一候选与冲突，不直接用于游戏加载。
    parser.add_argument("--output-file", type=Path, required=True, help="跨行诊断JSON输出文件")
    args = parser.parse_args()
    audit(args.cache_dir, args.output_file)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
