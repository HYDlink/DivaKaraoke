#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""将方案B完整声学候选导成独立v4游戏试验旁路，保留方案A。"""
import json
from pathlib import Path
import shutil
import sys

import build_character_timeline as source
import character_timing_format as fmt
from align_singing_benchmark import ChineseParser, digest, save


def clusters(text: str) -> list[str]:
    """把小拗音附在前字形成显示簇，促音仍保留独立单元。"""
    result = []
    for ch in text:
        if ch in "ぁぃぅぇぉゃゅょゎァィゥェォャュョヮ" and result:
            result[-1] += ch
        else:
            result.append(ch)
    return result


def compile_row(row: dict, item: dict, audio: dict) -> dict:
    """依据来源消费和原token时段构造正文及Ruby，不按整行或汉字数均分。"""
    units = audio["kana_units"]
    if [(u["kana"], u["roman"]) for u in units] != [(u["kana"], u["roman"]) for u in item["reading_units"]]:
        raise ValueError("声学假名未完整对应原读音。")
    spans, rubies = [], []
    for segment in item["reading_segments"]:
        first, last = segment["first_unit"], segment["last_unit"]
        if first == last:
            if any(c not in fmt.DECORATIONS for c in segment["text"]):
                raise ValueError("有普通正文没有声学单元。")
            continue
        pieces = clusters(segment["text"])
        groups = [(segment["start"], segment["length"], first, last)]
        if segment["kind"] in {"kana", "katakana"} and len(pieces) == last - first:
            position = segment["start"]
            groups = []
            for index, piece in enumerate(pieces):
                groups.append((position, fmt.utf16_length(piece), first + index, first + index + 1))
                position += fmt.utf16_length(piece)
        for position, length, begin, end in groups:
            spans.append({"start": position, "length": length, "reading": "".join(u["kana"] for u in units[begin:end]),
                          "granularity": "character" if length == 1 else "cluster" if end - begin == 1 else "group",
                          "steps": [{"start_ms": round(units[i]["start_ms"]), "end_ms": round(units[i]["end_ms"]),
                                     "from": i - begin, "to": i - begin + 1, "denominator": end - begin, "basis": "audio_ctc"} for i in range(begin, end)]})
    for number, ruby in enumerate(item["ruby_spans"], 1):
        matches = [s for s in item["reading_segments"] if (s["start"], s["length"]) == (ruby["start"], ruby["length"])]
        if len(matches) != 1:
            raise ValueError("Ruby无法唯一对应正文来源范围。")
        segment = matches[0]
        selected = units[segment["first_unit"]:segment["last_unit"]]
        combined = "".join(u["kana"] for u in selected)
        if source.reading.phonetic_key(combined) != source.reading.phonetic_key(ruby["ruby"]) or fmt.utf16_length(combined) != fmt.utf16_length(ruby["ruby"]):
            raise ValueError("Ruby发音单元无法完整消费。")
        cursor = 0
        for unit in selected:
            length = fmt.utf16_length(unit["kana"])
            rubies.append({"span": number, "start": cursor, "length": length, "start_ms": round(unit["start_ms"]),
                           "end_ms": round(unit["end_ms"]), "basis": "audio_ctc"})
            cursor += length
    covered = {i for span in spans for i in range(span["start"], span["start"] + span["length"])}
    cursor = 0
    for ch in row["text"]:
        if ch not in fmt.DECORATIONS and cursor not in covered:
            raise ValueError("正文覆盖不完整。")
        cursor += fmt.utf16_length(ch)
    previous = max(0, row["start_ms"] - 1000)
    for span in spans:
        for step in span["steps"]:
            if step["start_ms"] < previous or step["end_ms"] <= step["start_ms"] or step["end_ms"] > row["end_ms"] + 1000:
                raise ValueError("声学时段不单调、为空或超出显式音频缓冲范围。")
            previous = step["end_ms"]
    return {"line": row["line"], "text": row["text"], "start_ms": row["start_ms"], "end_ms": row["end_ms"], "mode": "timed", "spans": spans, "rubies": rubies}


def export(root: Path, cache: Path, output: Path) -> dict:
    """逐曲导出全行合同；非法候选只回退该行，独立记录试验数量。"""
    output.mkdir(parents=True, exist_ok=True)
    entries = json.loads((cache / "export-manifest.json").read_text(encoding="utf-8"))["entries"]
    records = []
    for entry in entries:
        pv = int(entry["pv_id"])
        prefix = f"PV{pv:03d}"
        timeline = json.loads((cache / (prefix + ".json")).read_text(encoding="utf-8"))
        rows = source.read_srt_binding(cache / (prefix + ".json"), timeline)
        path = root / "songs" / prefix / "input-manifest.json"
        manifest = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"items": []}
        items = {r["runtime_line"]: r for r in manifest["items"]}
        document = {"schema_version": 4, "pv_id": pv, "srt_sha256": digest(cache / (prefix + ".srt")),
                    "ruby_sha256": digest(cache / (prefix + ".ruby.tsv")), "lines": []}
        audit = []
        for number, original in enumerate(rows, 1):
            row = {**original, "line": number}
            compiled = {"line": number, "text": row["text"], "start_ms": row["start_ms"], "end_ms": row["end_ms"], "mode": "fallback", "spans": [], "rubies": []}
            try:
                item = items[number]
                if item["text"] != row["text"]:
                    raise ValueError("当前SRT正文与候选不符。")
                for suffix in (".srt", ".ruby.tsv"):
                    if manifest["inputs"][str((cache / (prefix + suffix)).resolve())] != document["srt_sha256" if suffix == ".srt" else "ruby_sha256"]:
                        raise ValueError("音频候选绑定的是旧SRT/Ruby。")
                audio = json.loads((root / "songs" / prefix / "results" / f"row{number:02d}-vocal.json").read_text(encoding="utf-8"))
                compiled = compile_row(row, item, audio)
                reason = "音频原始候选供人工验收，非精度通过"
            except (KeyError, OSError, ValueError) as error:
                reason = str(error)
            document["lines"].append(compiled)
            audit.append({"line": number, "mode": compiled["mode"], "reason": reason})
        for suffix in (".srt", ".ruby.tsv"):
            shutil.copy2(cache / (prefix + suffix), output / (prefix + suffix))
        # 离线宿主同时验证既有歌手生命周期；仅复制原歌手数据，不重新判定身份。
        singer = cache / (prefix + ".singers.tsv")
        if singer.exists():
            shutil.copy2(singer, output / singer.name)
        (output / (prefix + ".timing.tsv")).write_text(fmt.serialize(document), encoding="utf-8")
        save(output / (prefix + ".audio.audit.json"), {"pv_id": pv, "schema": 4, "basis": "audio_ctc", "precision": "未验收", "runtime": document, "lines": audit})
        records.append({"pv_id": pv, "lines": len(rows), "preview_lines": sum(r["mode"] == "timed" for r in document["lines"]),
                        "file": prefix + ".timing.tsv", "sha256": digest(output / (prefix + ".timing.tsv"))})
    result = {"state": "游戏试验候选，声学精度未验收", "songs": len(records), "preview_lines": sum(r["preview_lines"] for r in records), "records": records}
    save(output.parent / "preview-manifest.json", result)
    print(f"方案B游戏候选导出：{len(records)}首、{result['preview_lines']}行；A文件未修改。")
    return result


def main() -> int:
    """接收独立B结果、原歌词与新输出目录，生成游戏试验文件。"""
    sys.stdout.reconfigure(encoding="utf-8")
    parser = ChineseParser(description="导出方案B游戏试验旁路。", add_help=False, usage="%(prog)s [选项]")
    parser._optionals.title = "选项"
    parser.add_argument("-h", "--help", action="help", help="显示帮助")
    # B目录参数：只消费声学结果和唯一的读音消费范围。
    parser.add_argument("--audio-dir", type=Path, required=True, help="方案B结果目录")
    # 原缓存参数：绑定当前实际SRT/Ruby，不使用其口型边界。
    parser.add_argument("--cache-dir", type=Path, required=True, help="原成功歌词缓存")
    # 输出结果目录参数：写独立v4游戏试验文件和审计，不能覆盖A缓存。
    parser.add_argument("--output-dir", type=Path, required=True, help="独立B游戏候选缓存")
    args = parser.parse_args()
    if args.output_dir.resolve() == args.cache_dir.resolve():
        raise ValueError("方案B输出不能覆盖方案A缓存。")
    export(args.audio_dir, args.cache_dir, args.output_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
