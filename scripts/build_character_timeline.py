#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""通过已有歌词/读音与口型事件自动生成字级时间候选，明确保留未解行。"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

import build_singer_timeline as source_reader
import character_timing_format as fmt
import furigana_alignment as reading
from character_timing_format import alignment_evidence
from export_lyrics import ChineseArgumentParser

ROOT = Path(__file__).resolve().parents[1]
PROFILE = {24: "a", 25: "o", 31: "i", 32: "e"}
ALGORITHM = "mouth-proxy-v1"


def read_srt_binding(cache: Path, timeline: dict) -> list[dict]:
    """逐块核对最终SRT的时间与全文，保留现有行显示窗口。"""
    srt = cache.with_suffix(".srt").read_text(encoding="utf-8-sig")
    blocks = []
    for number, row in enumerate(timeline["lines"], 1):
        start = source_reader.extractor.format_srt_timestamp(row["start_ms"])
        end = source_reader.extractor.format_srt_timestamp(row["end_ms"])
        blocks.append(f"{number}\n{start} --> {end}\n{row['text']}")
    if srt != "\n\n".join(blocks) + "\n\n":
        raise ValueError("最终SRT与来源时间线不一致，拒绝绑定字级时间。")
    return [row for row in timeline["lines"] if row["text"] and row["end_ms"] >= row["start_ms"]]


def parse_units(fragment: str, offset: int) -> list[dict]:
    """严格把来源罗马音拆成带消费范围的发音单元，促音/拨音不冒充普通元音。"""
    result, cursor = [], 0
    while cursor < len(fragment):
        char = fragment[cursor]
        if char == "n" and (cursor + 1 == len(fragment) or fragment[cursor + 1] not in "aiueoy"):
            token, kana, vowel = "n", "ん", None
        elif cursor + 1 < len(fragment) and char == fragment[cursor + 1] and char not in "aiueon":
            token, kana, vowel = char, "っ", None
        else:
            token = next((fragment[cursor:cursor + size] for size in (3, 2, 1)
                          if fragment[cursor:cursor + size] in reading.ROMAN), None)
            if token is None:
                raise ValueError("来源包含未支持的发音单元。")
            kana, vowel = reading.ROMAN[token], token[-1].replace("u", "o")
        result.append({"roman": token, "kana": kana, "vowel": vowel,
                       "source_start": offset + cursor, "source_end": offset + cursor + len(token)})
        cursor += len(token)
    return result


def compile_line(row: dict, audit_row: dict, mouths: list[dict], next_raw: int) -> tuple[dict, dict]:
    """为完整同序且能确定范围的行编译口型代理时间，未解终点不擅自填成发声时间。"""
    result = {"line": audit_row["runtime_index"], "start_ms": row["start_ms"], "end_ms": row["end_ms"],
              "text": row["text"], "mode": "fallback", "spans": [], "rubies": []}
    evidence = {"reason": "unresolved", "basis": "mouth_proxy", "actual_error_ms": None, "units": [], "segments": []}
    alignment = audit_row.get("alignment", {})
    if audit_row["japanese"] != row["text"] or alignment.get("status") != "aligned":
        evidence["reason"] = "reading_unresolved"
        return result, evidence
    if row["end_ms"] <= row["start_ms"]:
        evidence["reason"] = "nonpositive_line_duration"
        return result, evidence
    try:
        for segment in alignment["segments"]:
            choices = segment["candidates"]
            if len(choices) != 1:
                raise ValueError("正文与读音边界不唯一。")
            choice = choices[0]
            units = parse_units(choice["source_fragment"], choice["source_start"]) if choice["source_fragment"] else []
            evidence["segments"].append({**segment, "units": units})
            evidence["units"].extend(units)
    except ValueError as error:
        evidence.update(reason="reading_unit_unresolved", detail=str(error))
        return result, evidence
    selected = [event for event in mouths if row["raw_time"] <= event["raw_time"] < next_raw and event["params"][2] in PROFILE]
    expected = "".join(unit["vowel"] for unit in evidence["units"] if unit["vowel"])
    actual = "".join(PROFILE[event["params"][2]] for event in selected)
    evidence.update(expected_classes=expected, actual_classes=actual, alignment=alignment_evidence(expected, actual),
                    event_indices=[event["index"] for event in selected])
    if expected != actual or not expected:
        evidence["reason"] = "vowel_sequence_unresolved"
        return result, evidence
    if any(unit["vowel"] is None for unit in evidence["units"]):
        evidence["reason"] = "nonvowel_boundary_unresolved"
        return result, evidence
    # 相邻动画命令作为实验代理终点，明确不是音频发声终点；28不被标为真实静音。
    for unit, event in zip(evidence["units"], selected):
        following = next((item for item in mouths if item["index"] > event["index"]), None)
        if following is None:
            evidence["reason"] = "terminal_boundary_missing"
            return result, evidence
        start, end = fmt.milliseconds(event["raw_time"]), fmt.milliseconds(following["raw_time"])
        if start < row["start_ms"] or end > row["end_ms"] or end <= start:
            evidence["reason"] = "boundary_outside_line"
            return result, evidence
        unit.update(start_ms=start, end_ms=end, command_index=event["index"], command_offset=event["offset"],
                    raw_start=event["raw_time"], raw_proxy_end=following["raw_time"], basis="mouth_proxy")
    for segment in evidence["segments"]:
        units = segment["units"]
        if not units:
            if any(char.isalnum() for char in segment["text"]):
                evidence["reason"] = "untimed_spoken_text"
                return {**result, "spans": [], "rubies": []}, evidence
            continue
        if segment["kind"] == "kanji":
            groups = [(segment["start"], segment["length"], units)]
        elif segment["kind"] in {"kana", "katakana"}:
            if sum(len(unit["kana"]) for unit in units) != segment["length"]:
                evidence["reason"] = "kana_display_mapping_unresolved"
                return {**result, "spans": [], "rubies": []}, evidence
            groups, cursor = [], segment["start"]
            for unit in units:
                groups.append((cursor, len(unit["kana"]), [unit]))
                cursor += len(unit["kana"])
        else:
            evidence["reason"] = "unsupported_spoken_script"
            return {**result, "spans": [], "rubies": []}, evidence
        for start, length, group_units in groups:
            result["spans"].append({"start": fmt.utf16_length(row["text"][:start]),
                                    "length": fmt.utf16_length(row["text"][start:start + length]),
                                    "reading": "".join(unit["kana"] for unit in group_units),
                                    "granularity": "character" if length == 1 else "group" if segment["kind"] == "kanji" else "cluster",
                                    "steps": [{"start_ms": unit["start_ms"], "end_ms": unit["end_ms"],
                                               "from": index, "to": index + 1, "denominator": len(group_units), "basis": "mouth_proxy"}
                                              for index, unit in enumerate(group_units)]})
    for index, ruby in enumerate(audit_row["spans"], 1):
        candidates = [segment for segment in evidence["segments"] if segment["start"] == ruby["start"] and segment["length"] == ruby["length"]]
        if len(candidates) != 1:
            evidence["reason"] = "ruby_mapping_unresolved"
            return {**result, "spans": [], "rubies": []}, evidence
        units = candidates[0]["units"]
        if reading.phonetic_key("".join(unit["kana"] for unit in units)) != reading.phonetic_key(ruby["ruby"]):
            evidence["reason"] = "ruby_reading_changed"
            return {**result, "spans": [], "rubies": []}, evidence
        if sum(len(unit["kana"]) for unit in units) != len(ruby["ruby"]):
            evidence["reason"] = "ruby_length_unresolved"
            return {**result, "spans": [], "rubies": []}, evidence
        cursor = 0
        for unit in units:
            result["rubies"].append({"span": index, "start": fmt.utf16_length(ruby["ruby"][:cursor]),
                                     "length": fmt.utf16_length(unit["kana"]), "start_ms": unit["start_ms"],
                                     "end_ms": unit["end_ms"], "basis": "mouth_proxy"})
            cursor += len(unit["kana"])
    result["mode"], evidence["reason"] = "timed", "exact_sequence_mouth_proxy"
    return result, evidence


def build(cache: Path, output: Path, allow_proxy: bool = False) -> dict:
    """统一处理显式单曲的所有行，生成确定性审计和可回退时间旁路，不写入游戏。"""
    timeline = json.loads(cache.read_text(encoding="utf-8"))
    rows = read_srt_binding(cache, timeline)
    ruby_path = cache.with_suffix(".ruby.tsv")
    audit_path = cache.with_suffix(".ruby.audit.json")
    ruby_audit = json.loads(audit_path.read_text(encoding="utf-8"))
    by_index = {row["runtime_index"]: row for row in ruby_audit["rows"] if row.get("runtime_index")}
    expected_ruby = {str(index): ";".join(f"{span['start']}:{span['length']}:{span['ruby']}" for span in row["spans"])
                     for index, row in by_index.items()}
    actual_ruby = {}
    for record in ruby_path.read_text(encoding="utf-8-sig").splitlines():
        if not record or record.startswith("#"):
            continue
        index, value = record.split("\t", 1)
        if index in actual_ruby:
            raise ValueError("Ruby文件存在重复行号。")
        actual_ruby[index] = value
    if actual_ruby != expected_ruby or ruby_audit["pvId"] != timeline["pv_id"]:
        raise ValueError("实际Ruby与正文读音审计不一致。")
    commands, lyric_events, pv_end = source_reader.read_commands(Path(timeline["source"]["dsc"]), Path(timeline["source"]["opcode_db"]))
    databases = [Path(path) for path in timeline["source"]["pv_db"]]
    rebuilt = source_reader.extractor.build_lines(lyric_events, source_reader.extractor.load_lyrics(databases, timeline["pv_id"], True), pv_end)
    keys = ("start_ms", "end_ms", "text", "lyric_id", "raw_time")
    if [tuple(row[key] for key in keys) for row in rebuilt] != [tuple(row[key] for key in keys) for row in timeline["lines"]]:
        raise ValueError("当前源DSC/正文与最终时间线不一致。")
    mouths = [command for command in commands if command["name"] == "MOUTH_ANIM"]
    profile_ok = bool(mouths) and all(command["branch"] == 0 and command["params"][0] == 0
                                                    and command["params"][2] in {*PROFILE, 28} for command in mouths)
    profile_ok = profile_ok and not any(command["name"] in {"EDIT_MOUTH", "EDIT_MOUTH_ANIM"} for command in commands)
    _, performers, _ = source_reader.read_performers([Path(path) for path in timeline["source"]["pv_db"]], timeline["pv_id"])
    profile_ok = profile_ok and len(performers) == 1 and all(performers.values())
    profile_ok = profile_ok and all(a["raw_time"] <= b["raw_time"] for a, b in zip(mouths, mouths[1:]))
    document = {"schema_version": 1, "pv_id": timeline["pv_id"], "algorithm": ALGORITHM,
                "srt_sha256": fmt.checksum(cache.with_suffix(".srt")), "ruby_sha256": fmt.checksum(ruby_path), "lines": []}
    evidence_rows = []
    for number, row in enumerate(rows, 1):
        next_raw = min((item["raw_time"] for item in timeline["lines"] if item["raw_time"] > row["raw_time"]), default=row["end_ms"] * 100)
        audit_row = by_index.get(number)
        if audit_row is None:
            raise ValueError("读音审计遗漏有效歌词行。")
        compiled, evidence = compile_line(row, audit_row, mouths, next_raw)
        if not profile_ok:
            compiled.update(mode="fallback", spans=[], rubies=[])
            evidence["reason"] = "unsupported_mouth_profile_or_slots"
        candidate = compiled["mode"] == "timed"
        if candidate and not allow_proxy:
            compiled = {**compiled, "mode": "fallback", "spans": [], "rubies": []}
        document["lines"].append(compiled)
        evidence_rows.append({"line": number, "lyric_id": row["lyric_id"], "text": row["text"],
                              "candidate": candidate, "published": compiled["mode"] == "timed", **evidence})
    audit = {"schema_version": 1, "pv_id": timeline["pv_id"], "algorithm": ALGORITHM, "profile": "official-24-25-31-32-experimental",
             "allow_mouth_proxy": allow_proxy, "precision": {"storage_ms": 1, "raw_unit_ms": 0.01, "measured_vocal_error_ms": None,
                "basis": "动画命令代理时段；未验证真实发声起止，28不当作真实静音"},
             "inputs": {"cache": source_reader.digest(cache), "srt": source_reader.digest(cache.with_suffix('.srt')),
                        "ruby": source_reader.digest(ruby_path), "reading_audit": source_reader.digest(audit_path),
                        "dsc": source_reader.digest(Path(timeline["source"]["dsc"])),
                        "generator": source_reader.digest(Path(__file__))},
             "line_count": len(rows), "candidate_lines": sum(row["candidate"] for row in evidence_rows),
             "published_lines": sum(row["mode"] == "timed" for row in document["lines"]),
             "reason_counts": dict(Counter(row["reason"] for row in evidence_rows)), "lines": evidence_rows,
             "runtime": document}
    output.mkdir(parents=True, exist_ok=True)
    prefix = f"PV{timeline['pv_id']:03d}"
    (output / f"{prefix}.timing.tsv").write_text(fmt.serialize(document), encoding="utf-8")
    (output / f"{prefix}.timing.audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return audit


def main() -> int:
    """运行显式单曲生成器，默认只发布回退状态，实验口型时间需明确启用。"""
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = ChineseArgumentParser(description="离线生成字级口型时间候选，保留所有未解行。", add_help=False)
    parser.add_argument("-h", "--help", action="help", help="显示帮助并退出。")
    # 缓存输入参数：读取同名SRT/Ruby及已记录的源DSC，不接受曲目白名单补丁。
    parser.add_argument("--cache", type=Path, required=True, help="已有单曲JSON时间线，同目录需有SRT/Ruby及读音审计。")
    # 输出结果目录参数：仅保存派生字级时间及审计，不覆盖输入和游戏文件。
    parser.add_argument("--output-dir", type=Path, required=True, help="字级时间与中文证据审计的输出目录。")
    # 实验启用参数：接受口型动画作为代理时间，不能因此宣称音频起止精度通过。
    parser.add_argument("--allow-mouth-proxy", action="store_true", help="发布明确标记的实验口型代理时间；默认仅候选审计。")
    args = parser.parse_args()
    try:
        audit = build(args.cache, args.output_dir, args.allow_mouth_proxy)
    except (OSError, ValueError, KeyError) as error:
        print(f"字级生成失败：{error}", file=sys.stderr)
        return 1
    print(f"字级生成完成：PV{audit['pv_id']:03d}，{audit['line_count']}行，候选{audit['candidate_lines']}行，实验发布{audit['published_lines']}行。")
    print("时间存储单位为1毫秒；真实发声误差尚未验证，未解行继续整句渐变。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
