#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""将方案B完整声学候选导成独立v4游戏试验旁路，保留方案A。"""
import json
import re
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


def uncertain_short_boundaries(item: dict, audio: dict) -> dict[int, str]:
    """仅把一两帧的纯元音/促音内部界设为未知，不拉长或改写原始声学时刻。"""
    units, original = audio["kana_units"], item["reading_units"]
    frame = audio.get("yohane_ratio_ms", audio.get("nominal_frame_stride_ms", 20))
    word_ends, count = set(), 0
    for word in re.findall("[a-z']+", item["romaji"].lower()):
        count += len(word)
        word_ends.add(count)
    ends, count = [], 0
    for unit in original:
        count += len(unit["roman"])
        ends.append(count)
    result = {}
    for i, unit in enumerate(units):
        if unit["end_ms"] - unit["start_ms"] > frame * 2.01:
            continue
        if i and unit["roman"] in "aiueo" and len(unit["roman"]) == 1:
            previous = units[i - 1]
            same_vowel = previous["roman"][-1:] == unit["roman"]
            same_word = ends[i - 1] not in word_ends
            if unit["start_ms"] - previous["end_ms"] <= frame * 2.01 and previous["roman"][-1:] in set("aiueo") and (same_vowel or same_word):
                result[i] = "一两帧纯元音与前音连读，显示内部边界未知"
        if unit["kana"] == "っ" and i + 1 < len(units) and ends[i] not in word_ends:
            if units[i + 1]["start_ms"] - unit["end_ms"] <= frame * 2.01:
                result[i + 1] = "一两帧促音与后音组成显示簇，保留原促音"
    return result


def compile_row(row: dict, item: dict, audio: dict) -> dict:
    """依据来源消费和原token时段构造正文及Ruby，不按整行或汉字数均分。"""
    if item.get("number_candidates") and not audio.get("number_reading_verified"):
        raise ValueError("数字候选尚未比较声学证据，禁止默认采用第一种读法。")
    units = audio["kana_units"]
    if [(u["kana"], u["roman"]) for u in units] != [(u["kana"], u["roman"]) for u in item["reading_units"]]:
        raise ValueError("声学假名未完整对应原读音。")
    spans, rubies = [], []
    uncertain = uncertain_short_boundaries(item, audio)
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
                          "granularity": "group" if segment["kind"]=="latin" else "character" if length == 1 else "cluster" if end - begin == 1 else "group",
                          "_first_unit": begin, "_last_unit": end,
                          "steps": [{"start_ms": round(units[i]["start_ms"]), "end_ms": round(units[i]["end_ms"]),
                                     "from": i - begin, "to": i - begin + 1, "denominator": end - begin, "basis": "audio_ctc"} for i in range(begin, end)]})
    joined = []
    for span in spans:
        if joined and span["_first_unit"] in uncertain and joined[-1]["start"] + joined[-1]["length"] == span["start"]:
            previous = joined[-1]
            previous["length"] += span["length"]
            previous["reading"] += span["reading"]
            previous["_last_unit"] = span["_last_unit"]
            previous["granularity"] = "group"
        else:
            joined.append(span)
    spans = joined
    for span in spans:
        begin, end = span.pop("_first_unit"), span.pop("_last_unit")
        cuts = [begin] + [i for i in range(begin + 1, end) if i not in uncertain] + [end]
        span["steps"] = [{"start_ms": round(units[a]["start_ms"]), "end_ms": round(units[b - 1]["end_ms"]),
                          "from": a - begin, "to": b - begin, "denominator": end - begin, "basis": "audio_ctc"} for a, b in zip(cuts, cuts[1:])]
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
        first, last = segment["first_unit"], segment["last_unit"]
        cuts = [first] + [i for i in range(first + 1, last) if i not in uncertain] + [last]
        for begin, end in zip(cuts, cuts[1:]):
            length = fmt.utf16_length("".join(u["kana"] for u in units[begin:end]))
            rubies.append({"span": number, "start": cursor, "length": length, "start_ms": round(units[begin]["start_ms"]),
                           "end_ms": round(units[end - 1]["end_ms"]), "basis": "audio_ctc"})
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
    return {"line": row["line"], "text": row["text"], "start_ms": row["start_ms"], "end_ms": row["end_ms"], "mode": "timed", "spans": spans, "rubies": rubies,
            "display_uncertain_boundaries": uncertain}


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
        unresolved = {r["line"]: r["reason"] for r in manifest.get("unresolved_rows", [])}
        document = {"schema_version": 4, "pv_id": pv, "srt_sha256": digest(cache / (prefix + ".srt")),
                    "ruby_sha256": digest(cache / (prefix + ".ruby.tsv")), "lines": []}
        audit = []
        for number, original in enumerate(rows, 1):
            row = {**original, "line": number}
            compiled = {"line": number, "text": row["text"], "start_ms": row["start_ms"], "end_ms": row["end_ms"], "mode": "fallback", "spans": [], "rubies": []}
            try:
                if number not in items:
                    raise ValueError(unresolved.get(number, "没有该行的完整声学输入清单，未进入对齐。"))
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
