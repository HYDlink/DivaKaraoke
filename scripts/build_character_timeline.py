#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""通过已有歌词/读音与口型事件自动生成字级时间候选，明确保留未解行。"""
from __future__ import annotations

import argparse
from collections import Counter
from itertools import groupby
import json
from pathlib import Path
import re
import sys

import build_singer_timeline as source_reader
import character_timing_format as fmt
import furigana_alignment as reading
import mouth_event_model
from character_timing_format import alignment_evidence
from export_lyrics import ChineseArgumentParser

ROOT = Path(__file__).resolve().parents[1]
PROFILE = {24: "a", 25: "o", 31: "i", 32: "e"}
ALGORITHM = "mouth-proxy-v4"


def unique_reading_choice(segment: dict) -> dict:
    """按来源消费范围和实际假名语义去重，不把相同发音的不同证据标签当成歧义。"""
    unique = {}
    for item in segment["candidates"]:
        fragment = item["source_fragment"]
        units = segment_units(segment, item) if fragment else []
        key = (item["source_start"], item["source_end"], tuple((u["kana"], u["vowel"]) for u in units))
        unique.setdefault(key, item)
    if len(unique) != 1:
        raise ValueError("正文与读音边界不唯一。")
    return next(iter(unique.values()))


def optional_mouth_alignment(units: list[dict], actual: str | tuple[str, ...], repeated: bool = False, shared: bool | set[int] = False) -> list[list[int]] | None:
    """穷举动态规划中的合法边界：元音必须同序匹配，ん/っ可保持前一口型或不新增事件。"""
    # 同类重复和共用事件不会改变元音变化顺序；先验证必要条件，避免全库反复建立无解矩阵。
    expected_runs = [v for v, _ in groupby(u["vowel"] for u in units if u["vowel"])]
    if isinstance(actual, str) and expected_runs != [v for v, _ in groupby(actual)]:
        return None
    n, m = len(units), len(actual)
    held, previous = [], None
    for unit in units:
        if unit["vowel"] is not None:
            previous = unit["vowel"]
        held.append(previous)
    transitions = []
    for i, unit in enumerate(units):
        choices = []
        for j in range(m+1):
            share_here = shared is True or isinstance(shared, set) and i in shared
            ends = [j] if unit["vowel"] is None or share_here and i > 0 and held[i] == held[i - 1] else []
            end = j
            while end < m and held[i] is not None and held[i] in actual[end]:
                end += 1
                ends.append(end)
                if not repeated or unit["vowel"] is None:
                    break
            choices.append(ends)
        transitions.append(choices)
    forward = [[False] * (m + 1) for _ in range(n + 1)]
    forward[0][0] = True
    for i, unit in enumerate(units):
        for j in range(m + 1):
            if not forward[i][j]:
                continue
            for end in transitions[i][j]:
                forward[i+1][end] = True
    if not forward[n][m]:
        return None
    backward = [[False] * (m + 1) for _ in range(n + 1)]
    backward[n][m] = True
    for i in range(n - 1, -1, -1):
        for j in range(m, -1, -1):
            backward[i][j] = any(backward[i+1][end] for end in transitions[i][j])
    return [[j for j in range(m + 1) if forward[i][j] and backward[i][j]] for i in range(n + 1)]


def joint_units_supported(groups: list[list[dict]]) -> bool:
    """短句借用相邻完整长句的证据预算，总计每句八个普通元音且每句至少三个，不裁短歌词。"""
    counts = [sum(bool(u["vowel"]) for u in units) for units in groups]
    classes = {u["vowel"] for units in groups for u in units if u["vowel"]}
    return bool(counts) and min(counts) >= 3 and sum(counts) >= 8 * len(groups) and len(classes) >= 3


def shared_run_blocks(units: list[dict], actual: str) -> list[int] | None:
    """至少八个元音变化段完整同序时，仅把同元音共用事件的内部字界标成未知，保留全部音节。"""
    if not isinstance(actual, str):
        return None
    effective, previous = [], None
    for unit in units:
        previous = unit["vowel"] or previous
        effective.append(previous)
    if not effective or None in effective:
        return None
    expected_runs = [(vowel, list(indices)) for vowel, indices in groupby(range(len(units)), key=lambda i: effective[i])]
    actual_runs = [(vowel, len(list(events))) for vowel, events in groupby(actual)]
    if (len(expected_runs) < 8 or len(set(actual)) < 3
            or [v for v, _ in expected_runs] != [v for v, _ in actual_runs]):
        return None
    blocked = []
    for (_, indices), (_, count) in zip(expected_runs, actual_runs):
        if sum(units[i]["vowel"] is not None for i in indices) > count:
            blocked.extend(indices[1:])
    return blocked or None


def proxy_bounds(event: dict, following: dict, row: dict, next_raw: int, evidence: dict,
                 allow_display_tail: bool = False) -> tuple[int, int]:
    """取得实验动画时段，只对同一原始行边界消除量化差，不放宽真实越界。"""
    start, end = fmt.milliseconds(event["raw_time"]), fmt.milliseconds(following["raw_time"])
    if (end == row["end_ms"] + 1 and following["raw_time"] <= next_raw
            and following["raw_time"] // 100 == row["end_ms"] == next_raw // 100):
        evidence.setdefault("quantization_adjustments", []).append({
            "command_index": following["index"], "raw_time": following["raw_time"],
            "rounded_ms": end, "bound_ms": row["end_ms"],
            "lyric_boundary_raw": next_raw,
            "reason": "原事件仍在原始歌词窗内，只消除同一整数毫秒桶的四舍五入/截断差，不放宽真实越界"})
        end = row["end_ms"]
    # 末字超出可见行窗时只约束显示完成时刻；单独标记，不把SRT终点当成声学终点。
    if (allow_display_tail and start < row["end_ms"] < end and following["raw_time"] >= next_raw):
        evidence["display_tail"] = {"event_index": event["index"], "raw_proxy_end": following["raw_time"],
                                    "proxy_end_ms": end, "display_end_ms": row["end_ms"],
                                    "basis": "display_end_proxy", "vocal_boundary": "未知"}
        end = row["end_ms"]
    lead = (row.get("_allow_mouth_lead", False) and event["raw_time"] == row.get("_selection_start")
            and max(0, row["start_ms"] - 1000) <= start < row["start_ms"] < end)
    if lead:
        evidence["mouth_lead"] = {"event_index": event["index"], "raw_start": event["raw_time"],
                                  "proxy_start_ms": start, "line_start_ms": row["start_ms"], "basis": "mouth_lead_proxy"}
    if (start < row["start_ms"] and not lead) or end > row["end_ms"] or end <= start:
        raise ValueError("boundary_outside_line")
    return start, end


def proxy_basis(index: int, count: int, evidence: dict) -> str:
    """为真正提前的首事件和受显示约束的末事件保留不同代理标签。"""
    if index == 0 and evidence.get("mouth_lead"):
        return "mouth_lead_proxy"
    if index == count - 1 and evidence.get("display_tail"):
        return "display_end_proxy"
    return "mouth_proxy"


def compile_group_line(result: dict, evidence: dict, audit_row: dict, selected: list[dict],
                       mouths: list[dict], next_raw: int) -> tuple[dict, dict]:
    """只把非唯一的显示边界合并为词组，保留所有合法口型路径，不伪造ん/っ独立时间。"""
    units = evidence["units"]
    boundaries = optional_mouth_alignment(units, evidence["actual_classes"])
    if boundaries is None:
        boundaries = optional_mouth_alignment(units, evidence["actual_classes"], True)
        if boundaries is not None:
            evidence["repeated_vowel_group"] = True
    blocked = None
    if boundaries is None and audit_row.get("_allow_shared_runs"):
        blocked = shared_run_blocks(units, evidence["actual_classes"])
        if blocked:
            boundaries = optional_mouth_alignment(units, evidence["actual_classes"], True, set(blocked))
            if boundaries is not None:
                evidence["shared_vowel_runs"] = {"internal_boundaries_unknown": blocked,
                    "normal_units_retained": sum(u["vowel"] is not None for u in units),
                    "basis": "同元音连续音节共用动画事件；全部音节保留，组内字界未知，不发布独立逐字时间"}
    blocked = set(blocked or [])
    if boundaries is None or not selected:
        evidence["reason"] = "optional_mouth_sequence_unresolved"
        return result, evidence
    evidence["optional_boundaries"] = boundaries
    event_bounds = []
    for event in selected:
        following = next((item for item in mouths if item["index"] > event["index"]), None)
        if following is None:
            evidence["reason"] = "terminal_boundary_missing"
            return result, evidence
        try:
            event_bounds.append(proxy_bounds(event, following, result, next_raw, evidence, event is selected[-1]))
        except ValueError as error:
            evidence["reason"] = str(error)
            return result, evidence
    atoms, offset = [], 0
    for segment in evidence["segments"]:
        local = segment["units"]
        if not local:
            if any(char.isalnum() for char in segment["text"]):
                evidence["reason"] = "untimed_spoken_text"
                return result, evidence
            continue
        if segment["kind"] == "kanji":
            atoms.append({"start": segment["start"], "end": segment["start"]+segment["length"],
                          "first": offset, "last": offset+len(local), "kind": "kanji"})
        elif segment["kind"] in {"kana", "katakana"} and sum(len(u["kana"]) for u in local) == segment["length"]:
            cursor = segment["start"]
            for i, unit in enumerate(local):
                atoms.append({"start": cursor, "end": cursor+len(unit["kana"]),
                              "first": offset+i, "last": offset+i+1, "kind": "kana"})
                cursor += len(unit["kana"])
        else:
            evidence["reason"] = "unsupported_spoken_script_or_mapping"
            return result, evidence
        segment["first_unit"], segment["last_unit"] = offset, offset+len(local)
        offset += len(local)
    spans, group_evidence, first_atom = [], [], 0
    for last_atom, atom in enumerate(atoms):
        first, last = atoms[first_atom]["first"], atom["last"]
        # 非元音与前面的显示单元合组；行首非元音则随下一单元，不能生成零时长字。
        if (len(boundaries[first]) != 1 or len(boundaries[last]) != 1
                or last in blocked
                or boundaries[last][0] <= boundaries[first][0]
                or (last < len(units) and units[last]["vowel"] is None)):
            continue
        begin, end = boundaries[first][0], boundaries[last][0]
        local = units[first:last]
        exact = (all(u["vowel"] is not None for u in local)
                 and all(len(boundaries[i]) == 1 for i in range(first, last+1))
                 and end-begin == len(local))
        start_text, end_text = atoms[first_atom]["start"], atom["end"]
        length = end_text-start_text
        granularity = ("character" if length == 1 else "cluster" if exact and first_atom == last_atom
                       and atom["kind"] == "kana" else "group")
        spans.append({"start": fmt.utf16_length(result["text"][:start_text]),
                      "length": fmt.utf16_length(result["text"][start_text:end_text]),
                      "reading": "".join(u["kana"] for u in local), "granularity": granularity,
                      "steps": [{"start_ms": event_bounds[j][0], "end_ms": event_bounds[j][1],
                                 "from": j-begin, "to": j-begin+1, "denominator": end-begin,
                                 "basis": proxy_basis(j, len(selected), evidence)} for j in range(begin, end)]})
        if not exact:
            group_evidence.append({"text": result["text"][start_text:end_text], "first_unit": first,
                                   "last_unit": last, "event_begin": begin, "event_end": end,
                                   "precision": "词组代理；未恢复组内每个字或非元音的独立边界"})
        first_atom = last_atom+1
    if first_atom != len(atoms) or not spans:
        evidence["reason"] = "group_boundary_unresolved"
        return result, evidence
    rubies = []
    for index, ruby in enumerate(audit_row["spans"], 1):
        segments = [s for s in evidence["segments"] if s["start"] == ruby["start"] and s["length"] == ruby["length"]]
        if len(segments) != 1:
            evidence["reason"] = "ruby_mapping_unresolved"
            return result, evidence
        segment = segments[0]
        first, last = segment["first_unit"], segment["last_unit"]
        combined = "".join(u["kana"] for u in units[first:last])
        if (reading.phonetic_key(combined) != reading.phonetic_key(ruby["ruby"])
                or len(combined) != len(ruby["ruby"])
                or len(boundaries[first]) != 1 or len(boundaries[last]) != 1 or first in blocked or last in blocked):
            evidence["reason"] = "ruby_group_boundary_unresolved"
            return result, evidence
        first_unit, cursor = first, 0
        for unit_end in range(first+1, last+1):
            if (len(boundaries[unit_end]) != 1 or boundaries[unit_end][0] <= boundaries[first_unit][0]
                    or unit_end in blocked
                    or (unit_end < last and units[unit_end]["vowel"] is None)):
                continue
            begin, end = boundaries[first_unit][0], boundaries[unit_end][0]
            kana = "".join(u["kana"] for u in units[first_unit:unit_end])
            rubies.append({"span": index, "start": fmt.utf16_length(ruby["ruby"][:cursor]),
                           "length": fmt.utf16_length(kana), "start_ms": event_bounds[begin][0],
                           "end_ms": event_bounds[end-1][1],
                           "basis": "mouth_lead_proxy" if begin == 0 and evidence.get("mouth_lead") else
                           "display_end_proxy" if evidence.get("display_tail") and end == len(selected) else "mouth_proxy"})
            cursor += len(kana)
            first_unit = unit_end
        if first_unit != last or cursor != len(ruby["ruby"]):
            evidence["reason"] = "ruby_group_coverage_unresolved"
            return result, evidence
    result.update(mode="timed", spans=spans, rubies=rubies)
    evidence.update(reason="optional_nonvowel_group_proxy" if group_evidence else "display_window_tail_proxy", groups=group_evidence,
                    quality="部分词组代理；完整保留歧义，不能当作组内逐字精度")
    if evidence.get("shared_vowel_runs"):
        evidence["reason"] = "shared_vowel_group_proxy"
    return result, evidence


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


def segment_units(segment: dict, choice: dict) -> list[dict]:
    """优先消费来源罗马音；固定假名的外来语或独立促音只恢复正文已明示的唱法。"""
    try:
        return parse_units(choice["source_fragment"], choice["source_start"])
    except ValueError:
        if segment["kind"] not in {"kana", "katakana"}:
            raise
    value = reading.hira(segment["text"])
    units, cursor, previous = [], 0, None
    while cursor < len(value):
        kana = value[cursor:cursor + 2]
        if kana not in reading.HIRA_ROMAN:
            kana = value[cursor]
        if kana in {"ん", "っ"}:
            vowel = None
        elif kana == "ー" and previous:
            vowel = previous
        else:
            forms = reading.HIRA_ROMAN.get(kana, [])
            classes = {form[-1].replace("u", "o") for form in forms if form[-1] in "aeiou"}
            if len(classes) != 1:
                raise ValueError("固定假名含未支持或不唯一的发音。")
            vowel = next(iter(classes))
        if vowel:
            previous = vowel
        units.append({"roman": choice["source_fragment"], "kana": kana, "vowel": vowel,
                      "source_start": choice["source_start"], "source_end": choice["source_end"],
                      "source_range_basis": "整个既有对齐单元；不声称英语字母到假名有逐字对应",
                      "reading_basis": "正文固定假名，来源片段本身非完整罗马音"})
        cursor += len(kana)
    return units


def compile_line(row: dict, audit_row: dict, mouths: list[dict], next_raw: int, allow_group: bool = False) -> tuple[dict, dict]:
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
            choice = unique_reading_choice(segment)
            units = segment_units(segment, choice) if choice["source_fragment"] else []
            evidence["segments"].append({**segment, "units": units})
            evidence["units"].extend(units)
    except ValueError as error:
        evidence.update(reason="reading_unit_unresolved", detail=str(error))
        return result, evidence
    for index in audit_row.get("_long_e_units", set()):
        unit = evidence["units"][index]
        if unit["kana"] != "い" or unit["vowel"] != "i":
            raise ValueError("长音候选只能作用于已核对的独立假名い。")
        unit.update(vowel="e", prior_vowel="i", pronunciation_basis="同一汉字读音内え段接い的长音唱法候选；音节及原假名保留")
    profile = audit_row.get("mouth_profile", PROFILE)
    selected = [event for event in mouths if row.get("_selection_start", row["raw_time"]) <= event["raw_time"] < next_raw
                and event["params"][2] in profile and not event.get("_boundary_only_candidate")]
    expected = "".join(unit["vowel"] for unit in evidence["units"] if unit["vowel"])
    options = [profile[event["params"][2]] for event in selected]
    actual = "".join(options) if all(len(value) == 1 for value in options) else tuple(options)
    evidence.update(expected_classes=expected, actual_classes=actual, alignment=alignment_evidence(expected, actual),
                    event_indices=[event["index"] for event in selected])
    marked = [e["index"] for e in mouths if row.get("_selection_start", row["raw_time"]) <= e["raw_time"] < next_raw
              and e.get("_boundary_only_candidate")]
    if marked:
        evidence["boundary_only_event_indices"] = marked
    if allow_group and any(unit["vowel"] is None for unit in evidence["units"]):
        return compile_group_line(result, evidence, audit_row, selected, mouths, next_raw)
    if expected != actual or not expected:
        if allow_group and expected:
            return compile_group_line(result, evidence, audit_row, selected, mouths, next_raw)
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
        try:
            start, end = proxy_bounds(event, following, row, next_raw, evidence)
        except ValueError as error:
            if allow_group:
                return compile_group_line(result, evidence, audit_row, selected, mouths, next_raw)
            evidence["reason"] = str(error)
            return result, evidence
        unit.update(start_ms=start, end_ms=end, command_index=event["index"], command_offset=event["offset"],
                    raw_start=event["raw_time"], raw_proxy_end=following["raw_time"],
                    basis="mouth_lead_proxy" if evidence.get("mouth_lead", {}).get("event_index") == event["index"] else "mouth_proxy")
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
                                               "from": index, "to": index + 1, "denominator": len(group_units), "basis": unit["basis"]}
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
                                     "end_ms": unit["end_ms"], "basis": unit["basis"]})
            cursor += len(unit["kana"])
    result["mode"], evidence["reason"] = "timed", "exact_sequence_mouth_proxy"
    return result, evidence


def compile_track(row: dict, audit_row: dict, track: list[dict], next_raw: int, allow_group: bool, profile: dict,
                  normalized_track: list[dict] | None = None) -> tuple[dict, dict]:
    """原事件完整匹配优先；仅在失败后试连续更新及短暂姿态备选，保护真实重复发音。"""
    compiled, evidence = compile_line(row, {**audit_row, "mouth_profile": profile}, track, next_raw, allow_group)
    if compiled["mode"] == "timed":
        evidence["event_representation"] = "original"
        return compiled, evidence
    if normalized_track is not None and normalized_track != track:
        trial, detail = compile_track(row, audit_row, normalized_track, next_raw, allow_group, profile)
        if trial["mode"] == "timed":
            detail["event_representation"] = "parameter_update_candidate"
            detail["original_reason"] = evidence["reason"]
            return trial, detail
    if any(e.get("_boundary_only_candidate") for e in track):
        return compiled, evidence
    if (not allow_group or compiled["mode"] == "timed"
            or evidence["reason"] not in {"vowel_sequence_unresolved", "optional_mouth_sequence_unresolved"}):
        return compiled, evidence
    bridges = mouth_event_model.transient_bridges(track, profile, row["raw_time"], next_raw)
    if len(evidence.get("expected_classes", "")) < 8:
        return compiled, evidence
    contextual = mouth_event_model.contextual_bridges(track, profile, row["raw_time"], next_raw)
    candidates = [bridges] + ([bridges + contextual] if contextual else [])
    for candidate in candidates:
        if not candidate:
            continue
        removed = {item["index"] for item in candidate}
        trial, detail = compile_line(row, {**audit_row, "mouth_profile": profile},
                                    [event for event in track if event["index"] not in removed], next_raw, allow_group)
        if trial["mode"] == "timed":
            detail["transient_bridges"] = candidate
            detail["prior_reason"] = evidence["reason"]
            detail["quality"] = "短暂姿态桥接代理；全部正常读音仍完整对应"
            return trial, detail
    return compiled, evidence


def recover_adjacent_tails(rows: list[dict], readings: dict, document: dict, evidence_rows: list[dict],
                           original: list[dict], normalized: list[dict], profile: dict, performers: dict) -> None:
    """用两句完整读音唯一切分，仅恢复前句误收的下一句预备口型；不改后句显示窗或成功行。"""
    for i, (first, second) in enumerate(zip(rows, rows[1:])):
        if document["lines"][i]["mode"] == "timed":
            continue
        a, b = evidence_rows[i].get("units", []), evidence_rows[i + 1].get("units", [])
        if not joint_units_supported([a, b]):
            continue
        end = rows[i + 2]["raw_time"] if i + 2 < len(rows) else second["end_ms"] * 100
        cuts = {}
        for representation, mouths in (("original", original), ("parameter_update_candidate", normalized)):
            local = [e for e in mouths if first["raw_time"] <= e["raw_time"] < end]
            if any(e["branch"] != 0 for e in local):
                continue
            for slot in sorted({e["params"][0] for e in local}):
                track = [e for e in mouths if e["params"][0] == slot]
                pair = [e for e in local if e["params"][0] == slot]
                if not performers.get(slot) or any(e["branch"] != 0 or e["params"][2] not in set(profile) | {8, 28} for e in pair):
                    continue
                voiced = [e for e in pair if e["params"][2] in profile]
                actual = "".join(profile[e["params"][2]] for e in voiced)
                boundaries = optional_mouth_alignment(a + b, actual)
                if boundaries is None:
                    boundaries = optional_mouth_alignment(a + b, actual, True)
                if boundaries is None or len(boundaries[len(a)]) != 1:
                    continue
                cut = boundaries[len(a)][0]
                if not 0 < cut < len(voiced) or voiced[cut]["raw_time"] >= second["raw_time"]:
                    continue
                key = (slot, voiced[cut - 1]["index"], voiced[cut]["index"])
                cuts.setdefault(key, []).append((representation, track, voiced, cut, actual))
        if len(cuts) != 1:
            continue
        variants = next(iter(cuts.values()))
        for representation, track, voiced, cut, actual in variants:
            # 已成功的后句是约束：联合推断不得重新归属其已接受的事件。
            if (document["lines"][i + 1]["mode"] == "timed"
                    and evidence_rows[i + 1].get("event_indices") != [e["index"] for e in voiced[cut:]]):
                continue
            boundary = voiced[cut]["raw_time"]
            compiled, evidence = compile_line(first, {**readings[i + 1], "mouth_profile": profile}, track, boundary, True)
            if compiled["mode"] != "timed":
                continue
            # 只接受所有普通显示字符完整覆盖的结果，括号读音等复杂显示保留原回退。
            covered = {j for span in compiled["spans"] for j in range(span["start"], span["start"] + span["length"])}
            cursor, complete = 0, True
            for char in first["text"]:
                complete = complete and (cursor in covered or char in fmt.DECORATIONS)
                cursor += fmt.utf16_length(char)
            if not complete:
                continue
            evidence["adjacent_assignment"] = {"following_line": i + 2, "slot": next(iter(cuts))[0],
                "boundary_event_index": voiced[cut]["index"], "boundary_raw": boundary,
                "original_line_boundary_raw": second["raw_time"], "complete_pair_classes": actual,
                "basis": "相邻两句全部正常音节完整对应且行间切分唯一；未恢复后句越过显示窗的时间"}
            evidence["event_representation"] = representation
            evidence["prior_reason"] = evidence_rows[i]["reason"]
            evidence_rows[i].update(evidence)
            evidence_rows[i].update(candidate=True, published=True, selected_slot=next(iter(cuts))[0])
            document["lines"][i] = compiled
            break


def recover_leading_mouths(rows: list[dict], readings: dict, document: dict, evidence_rows: list[dict],
                           original: list[dict], normalized: list[dict], profile: dict, performers: dict) -> None:
    """联合两句完整序列确认提前首事件，只允许一条跨行且仍在持续的首口型，不改SRT显示时间。"""
    pending = {}
    for i, (first, second) in enumerate(zip(rows, rows[1:])):
        if all(document["lines"][j]["mode"] == "timed" for j in (i, i + 1)):
            continue
        a, b = evidence_rows[i].get("units", []), evidence_rows[i + 1].get("units", [])
        if not joint_units_supported([a, b]):
            continue
        end = rows[i + 2]["raw_time"] if i + 2 < len(rows) else second["end_ms"] * 100
        solutions = {}
        for representation, mouths in (("original", original), ("parameter_update_candidate", normalized)):
            for slot in sorted(performers):
                if not performers[slot]:
                    continue
                track = [e for e in mouths if e["params"][0] == slot]
                prior = [e for e in track if e["raw_time"] < first["raw_time"] and e["params"][2] in profile]
                if not prior or first["raw_time"] - prior[-1]["raw_time"] > 100000:
                    continue
                local = [e for e in mouths if prior[-1]["raw_time"] <= e["raw_time"] < end]
                if any(e["branch"] != 0 for e in local):
                    continue
                pair = [e for e in local if e["params"][0] == slot]
                if any(e["params"][2] not in set(profile) | {8, 28} for e in pair):
                    continue
                extended = [e for e in pair if e["params"][2] in profile]
                if not extended or extended[0]["index"] != prior[-1]["index"]:
                    continue
                for head in (0, 1):
                    for tail in (0, 1):
                        selected = extended[head:len(extended) - tail]
                        if not selected:
                            continue
                        if tail:
                            following_units = evidence_rows[i + 2].get("units", []) if i + 2 < len(rows) else []
                            next_vowel = next((u["vowel"] for u in following_units if u["vowel"]), None)
                            if profile[extended[-1]["params"][2]] != next_vowel:
                                continue
                        actual = "".join(profile[e["params"][2]] for e in selected)
                        boundaries = optional_mouth_alignment(a + b, actual)
                        if boundaries is None:
                            boundaries = optional_mouth_alignment(a + b, actual, True)
                        if boundaries is None or len(boundaries[len(a)]) != 1:
                            continue
                        cut = boundaries[len(a)][0]
                        if not 0 < cut < len(selected):
                            continue
                        key = (slot, selected[0]["index"], selected[cut]["index"], selected[-1]["index"])
                        solutions.setdefault(key, []).append((representation, track, selected, cut, actual,
                                                              extended[-1]["raw_time"] if tail else end))
        if len(solutions) != 1:
            continue
        key, variants = next(iter(solutions.items()))
        chosen = {}
        for representation, track, selected, cut, actual, pair_end in variants:
            assigned = (selected[:cut], selected[cut:])
            if any(document["lines"][i + j]["mode"] == "timed"
                   and evidence_rows[i + j].get("event_indices") != [e["index"] for e in assigned[j]] for j in (0, 1)):
                continue
            for j, (row, events) in enumerate(zip((first, second), assigned)):
                index = i + j
                if document["lines"][index]["mode"] == "timed" or index in chosen:
                    continue
                start = events[0]["raw_time"]
                boundary = selected[cut]["raw_time"] if j == 0 else pair_end
                bound_row = {**row, "_selection_start": start, "_allow_mouth_lead": True}
                compiled, detail = compile_line(bound_row, {**readings[index + 1], "mouth_profile": profile}, track, boundary, True)
                if compiled["mode"] != "timed":
                    continue
                covered = {c for span in compiled["spans"] for c in range(span["start"], span["start"] + span["length"])}
                cursor, complete = 0, True
                for char in row["text"]:
                    complete = complete and (cursor in covered or char in fmt.DECORATIONS)
                    cursor += fmt.utf16_length(char)
                if not complete:
                    continue
                detail["joint_leading_assignment"] = {"pair": [i + 1, i + 2], "slot": key[0],
                    "event_representation": representation, "complete_pair_classes": actual,
                    "pair_first_event": key[1], "next_line_first_event": key[2], "pair_last_event": key[3],
                    "selection_start_raw": start, "selection_end_raw": boundary,
                    "basis": "两句全部正常音节完整对应，首/中/尾边界唯一；提前不超过一条持续口型且不超过1000ms；非统一偏移"}
                detail.update(selected_slot=key[0], candidate=True, published=True)
                chosen[index] = (compiled, detail)
        for index, (compiled, detail) in chosen.items():
            pending.setdefault(index, {})[json.dumps(compiled, ensure_ascii=False, sort_keys=True)] = (compiled, detail)
    for index, variants in pending.items():
        if len(variants) == 1:
            compiled, detail = next(iter(variants.values()))
            evidence_rows[index].update(prior_reason=evidence_rows[index]["reason"], **detail)
            document["lines"][index] = compiled
        else:
            evidence_rows[index]["joint_leading_rejection"] = "相邻句对推导出不同时间，保持回退"


def recover_three_line_windows(rows: list[dict], readings: dict, document: dict, evidence_rows: list[dict],
                               original: list[dict], normalized: list[dict], profile: dict, performers: dict) -> None:
    """以三句完整序列支持短句边界，所有行间切点及外部边界均唯一才生成候选，成功行作为固定约束。"""
    pending = {}
    for first_index in range(len(rows) - 2):
        indices = list(range(first_index, first_index + 3))
        if all(document["lines"][i]["mode"] == "timed" for i in indices):
            continue
        units_by_row = [evidence_rows[i].get("units", []) for i in indices]
        if not joint_units_supported(units_by_row):
            continue
        units = [u for group in units_by_row for u in group]
        offsets = [len(units_by_row[0]), len(units_by_row[0]) + len(units_by_row[1])]
        first = rows[first_index]
        end = rows[first_index + 3]["raw_time"] if first_index + 3 < len(rows) else rows[indices[-1]]["end_ms"] * 100
        solutions = {}
        for representation, mouths in (("original", original), ("parameter_update_candidate", normalized)):
            for slot in sorted(performers):
                if not performers[slot]:
                    continue
                track = [e for e in mouths if e["params"][0] == slot]
                prior = [e for e in track if e["raw_time"] < first["raw_time"] and e["params"][2] in profile]
                if not prior or first["raw_time"] - prior[-1]["raw_time"] > 100000:
                    continue
                local = [e for e in mouths if prior[-1]["raw_time"] <= e["raw_time"] < end]
                pair = [e for e in local if e["params"][0] == slot]
                if any(e["branch"] != 0 for e in local) or any(e["params"][2] not in set(profile) | {8, 28} for e in pair):
                    continue
                extended = [e for e in pair if e["params"][2] in profile]
                for head in (0, 1):
                    for tail in (0, 1):
                        selected = extended[head:len(extended) - tail]
                        if not selected:
                            continue
                        if tail:
                            following = evidence_rows[first_index + 3].get("units", []) if first_index + 3 < len(rows) else []
                            if profile[extended[-1]["params"][2]] != next((u["vowel"] for u in following if u["vowel"]), None):
                                continue
                        actual = "".join(profile[e["params"][2]] for e in selected)
                        bounds = optional_mouth_alignment(units, actual)
                        if bounds is None:
                            bounds = optional_mouth_alignment(units, actual, True)
                        if bounds is None or any(len(bounds[offset]) != 1 for offset in offsets):
                            continue
                        cuts = [0] + [bounds[offset][0] for offset in offsets] + [len(selected)]
                        if any(a >= b for a, b in zip(cuts, cuts[1:])):
                            continue
                        key = (slot, *(selected[cut]["index"] for cut in cuts[:-1]), selected[-1]["index"])
                        solutions.setdefault(key, []).append((representation, track, selected, cuts, actual,
                                                              extended[-1]["raw_time"] if tail else end))
        if len(solutions) != 1:
            continue
        key, variants = next(iter(solutions.items()))
        chosen = {}
        for representation, track, selected, cuts, actual, window_end in variants:
            assigned = [selected[a:b] for a, b in zip(cuts, cuts[1:])]
            if any(document["lines"][index]["mode"] == "timed"
                   and evidence_rows[index].get("event_indices") != [e["index"] for e in events]
                   for index, events in zip(indices, assigned)):
                continue
            for offset, (index, events) in enumerate(zip(indices, assigned)):
                if document["lines"][index]["mode"] == "timed" or index in chosen:
                    continue
                start = events[0]["raw_time"]
                stop = assigned[offset + 1][0]["raw_time"] if offset < 2 else window_end
                compiled, detail = compile_line({**rows[index], "_selection_start": start, "_allow_mouth_lead": True},
                    {**readings[index + 1], "mouth_profile": profile}, track, stop, True)
                if compiled["mode"] != "timed":
                    continue
                covered = {j for span in compiled["spans"] for j in range(span["start"], span["start"] + span["length"])}
                cursor, complete = 0, True
                for char in rows[index]["text"]:
                    complete = complete and (cursor in covered or char in fmt.DECORATIONS)
                    cursor += fmt.utf16_length(char)
                if not complete:
                    continue
                detail.update(joint_three_line_assignment={"lines": [i + 1 for i in indices], "slot": key[0],
                    "event_representation": representation, "complete_window_classes": actual,
                    "boundary_event_indices": list(key[1:]), "selection_start_raw": start, "selection_end_raw": stop,
                    "basis": "三句完整读音、总计至少24个普通元音、两个行间边界及首尾唯一；未解字界仍合组或回退"},
                    selected_slot=key[0], candidate=True, published=True)
                chosen[index] = (compiled, detail)
        for index, (compiled, detail) in chosen.items():
            pending.setdefault(index, {})[json.dumps(compiled, ensure_ascii=False, sort_keys=True)] = (compiled, detail)
    for index, variants in pending.items():
        if len(variants) == 1:
            compiled, detail = next(iter(variants.values()))
            detail.setdefault("prior_reason", evidence_rows[index]["reason"])
            evidence_rows[index].update(detail)
            document["lines"][index] = compiled
        else:
            evidence_rows[index]["three_line_rejection"] = "不同完整三句窗口推导出不同时间，保持回退"


def recover_branch_consensus(rows: list[dict], readings: dict, document: dict, evidence_rows: list[dict],
                             mouths: list[dict], profile: dict, performers: dict) -> None:
    """分别验证成功/失败口型分支，只有两条路径得到完全相同的正文与Ruby时段才可发布，不猜运行时分支。"""
    paths = {}
    for branch in (1, 2):
        selected = [{**event, "source_branch": event["branch"], "branch": 0}
                    for event in mouths if event["branch"] in {0, branch}]
        if any(a["raw_time"] > b["raw_time"] for a, b in zip(selected, selected[1:])):
            return
        normalized, _ = mouth_event_model.normalize_updates(selected)
        paths[branch] = (selected, normalized)
    for i, row in enumerate(rows):
        if document["lines"][i]["mode"] == "timed" or evidence_rows[i]["reason"] != "unsupported_branch_or_edit_mouth":
            continue
        end = rows[i + 1]["raw_time"] if i + 1 < len(rows) else row["end_ms"] * 100
        results = []
        for branch, (events, normalized) in paths.items():
            local = [e for e in events if row["raw_time"] <= e["raw_time"] < end]
            solutions = {}
            for slot in sorted({e["params"][0] for e in local if e["params"][2] not in {8, 28}}):
                if not performers.get(slot) or any(e["params"][2] not in set(profile) | {8, 28} for e in local if e["params"][0] == slot):
                    continue
                track = [e for e in events if e["params"][0] == slot]
                normalized_track = [e for e in normalized if e["params"][0] == slot]
                compiled, detail = compile_track(row, readings[i + 1], track, end, True, profile, normalized_track)
                classes = detail.get("expected_classes", "")
                if compiled["mode"] != "timed" or len(classes) < 8 or len(set(classes)) < 3:
                    continue
                covered = {j for span in compiled["spans"] for j in range(span["start"], span["start"] + span["length"])}
                cursor, complete = 0, True
                for char in row["text"]:
                    complete = complete and (cursor in covered or char in fmt.DECORATIONS)
                    cursor += fmt.utf16_length(char)
                if complete:
                    solutions[json.dumps(compiled, ensure_ascii=False, sort_keys=True)] = (compiled, detail, slot)
            if len(solutions) != 1:
                break
            results.append(next(iter(solutions.values())))
        if len(results) == 2 and results[0][0] == results[1][0]:
            compiled, detail, slot = results[0]
            detail.update(branch_consensus={"branches": [1, 2], "event_indices": [r[1]["event_indices"] for r in results],
                "basis": "两条分支独立完整匹配，正文和Ruby全部时间逐项相同；不假定游戏运行在哪条分支"},
                selected_slot=slot, candidate=True, published=True)
            detail.setdefault("prior_reason", evidence_rows[i]["reason"])
            evidence_rows[i].update(detail)
            document["lines"][i] = compiled


def retry_conditional_profiles(rows: list[dict], readings: dict, document: dict, evidence_rows: list[dict],
                               original: list[dict], normalized: list[dict], profile: dict,
                               candidates: list[dict], performers: dict, shared_only: bool = False) -> None:
    """仅对仍回退行试本曲已独立复核的编号候选；多解、未知事件或显示覆盖不完整均拒绝。"""
    for i, row in enumerate(rows):
        if document["lines"][i]["mode"] == "timed":
            continue
        end = rows[i + 1]["raw_time"] if i + 1 < len(rows) else row["end_ms"] * 100
        local = [e for e in original if row["raw_time"] <= e["raw_time"] < end]
        if any(e["branch"] != 0 for e in local):
            continue
        successes = {}
        for candidate in candidates:
            trial_profile = dict(profile)
            for code, vowel in candidate["mapping"].items():
                code = int(code)
                if (code < 0 or code in {8, 28} or vowel not in {"a", "i", "e", "o"}
                        or code in PROFILE and vowel != PROFILE[code]):
                    raise ValueError("本曲条件编号包含非法类别或覆盖了固定基准。")
                trial_profile[code] = vowel
            for code, values in candidate.get("allowed_classes", {}).items():
                code, values = int(code), set(values)
                if code in PROFILE or code < 0 or code in {8, 28} or values != {"a", "e"}:
                    raise ValueError("本曲复用姿态只能采用已复核的A/E二义候选，不能覆盖固定基准。")
                trial_profile[code] = "".join(sorted(values))
            candidate_original, candidate_normalized = original, normalized
            if candidate.get("event_policy") == "zero_as_boundary_candidate":
                candidate_original, policy = mouth_event_model.mark_zero_boundaries(original)
                candidate_normalized, _ = mouth_event_model.mark_zero_boundaries(normalized)
                if policy is None:
                    continue
            elif candidate.get("event_policy"):
                raise ValueError("本曲条件候选包含未知事件策略。")
            for slot in sorted({e["params"][0] for e in local}):
                if not performers.get(slot):
                    continue
                candidate_local = [e for e in candidate_original if row["raw_time"] <= e["raw_time"] < end and e["params"][0] == slot]
                if any(e["params"][2] not in set(trial_profile) | {8, 28} and not e.get("_boundary_only_candidate") for e in candidate_local):
                    continue
                track = [e for e in candidate_original if e["params"][0] == slot]
                normalized_track = [e for e in candidate_normalized if e["params"][0] == slot]
                compiled, detail = compile_track(row, readings[i + 1], track, end, True, trial_profile, normalized_track)
                classes = detail.get("expected_classes", "")
                if compiled["mode"] != "timed" or len(classes) < 8 or len(set(classes)) < 3:
                    continue
                if candidate.get("allowed_classes"):
                    # 学习多句规律后，每个实际应用行仍须有足量单值锚点，不能由A/E候选包办整句。
                    singles = [trial_profile[e["params"][2]] for e in candidate_local
                               if len(trial_profile.get(e["params"][2], "")) == 1]
                    if len(singles) < 8 or len(set(singles)) < 3:
                        continue
                if shared_only and not detail.get("shared_vowel_runs"):
                    continue
                covered = {j for span in compiled["spans"] for j in range(span["start"], span["start"] + span["length"])}
                cursor, complete = 0, True
                for char in row["text"]:
                    complete = complete and (cursor in covered or char in fmt.DECORATIONS)
                    cursor += fmt.utf16_length(char)
                if not complete:
                    continue
                detail.update(selected_slot=slot, candidate=True, published=True)
                if candidate["mapping"] or candidate.get("event_policy") or candidate.get("allowed_classes"):
                    detail["conditional_profile"] = candidate
                successes[json.dumps(compiled, ensure_ascii=False, sort_keys=True)] = (compiled, detail)
        if len(successes) == 1:
            compiled, detail = next(iter(successes.values()))
            detail.setdefault("prior_reason", evidence_rows[i]["reason"])
            evidence_rows[i].update(detail)
            document["lines"][i] = compiled
        elif successes:
            evidence_rows[i]["conditional_profile_rejection"] = "多个本曲编号候选得出不同时间，保持回退"


def retry_long_e_pronunciations(rows: list[dict], readings: dict, document: dict, evidence_rows: list[dict],
                                original: list[dict], normalized: list[dict], profile: dict,
                                candidates: list[dict], performers: dict) -> None:
    """只为同一汉字读音内的え段接い枚举长音唱法，保留全部音节、假名和所有可行结果的时间歧义。"""
    profiles = [(profile, None)] + [({**profile, **{int(k): v for k, v in c["mapping"].items()}}, c)
                                  for c in candidates if not c.get("event_policy")]
    for i, row in enumerate(rows):
        if document["lines"][i]["mode"] == "timed":
            continue
        eligible, offset = [], 0
        for segment in evidence_rows[i].get("segments", []):
            units = segment["units"]
            if segment["kind"] == "kanji":
                for index in range(1, len(units)):
                    if units[index]["kana"] == "い" and units[index - 1]["vowel"] == "e":
                        eligible.append(offset + index)
            offset += len(units)
        units = evidence_rows[i].get("units", [])
        anchors = [u["vowel"] for index, u in enumerate(units) if index not in eligible and u["vowel"]]
        if not 1 <= len(eligible) <= 3 or len(anchors) < 8 or len(set(anchors)) < 3:
            continue
        end = rows[i + 1]["raw_time"] if i + 1 < len(rows) else row["end_ms"] * 100
        local = [e for e in original if row["raw_time"] <= e["raw_time"] < end]
        if any(e["branch"] != 0 for e in local):
            continue
        successes = {}
        for mask in range(1, 1 << len(eligible)):
            changed = {index for bit, index in enumerate(eligible) if mask & (1 << bit)}
            trial_reading = {**readings[i + 1], "_allow_shared_runs": True, "_long_e_units": changed}
            for trial_profile, candidate in profiles:
                for slot in sorted({e["params"][0] for e in local}):
                    if not performers.get(slot) or any(e["params"][2] not in set(trial_profile) | {8, 28}
                            for e in local if e["params"][0] == slot):
                        continue
                    track = [e for e in original if e["params"][0] == slot]
                    normalized_track = [e for e in normalized if e["params"][0] == slot]
                    compiled, detail = compile_track(row, trial_reading, track, end, True, trial_profile, normalized_track)
                    if compiled["mode"] != "timed":
                        continue
                    covered = {j for span in compiled["spans"] for j in range(span["start"], span["start"] + span["length"])}
                    cursor, complete = 0, True
                    for char in row["text"]:
                        complete = complete and (cursor in covered or char in fmt.DECORATIONS)
                        cursor += fmt.utf16_length(char)
                    if not complete:
                        continue
                    detail.update(long_e_pronunciation={"unit_indices": sorted(changed),
                        "basis": "只在同一汉字读音内枚举え段接い的长音；保留原假名及音节，不改其他i，不推断真实声学精度"},
                        selected_slot=slot, candidate=True, published=True)
                    if candidate:
                        detail["conditional_profile"] = candidate
                    successes[json.dumps(compiled, ensure_ascii=False, sort_keys=True)] = (compiled, detail)
        if len(successes) == 1:
            compiled, detail = next(iter(successes.values()))
            detail.setdefault("prior_reason", evidence_rows[i]["reason"])
            evidence_rows[i].update(detail)
            document["lines"][i] = compiled
        elif successes:
            evidence_rows[i]["long_e_rejection"] = "多种长音候选产生不同时间，保持回退"


def retry_isolated_episodes(rows: list[dict], readings: dict, document: dict, evidence_rows: list[dict],
                            original: list[dict], normalized: list[dict], profile: dict,
                            candidates: list[dict], performers: dict) -> None:
    """长中性停顿隔离的单一片段完整包含本行唱法才采用；不删除段内事件，不裁短歌词。"""
    profiles = [(profile, None)] + [({**profile, **{int(k): v for k, v in candidate["mapping"].items()}}, candidate)
                                  for candidate in candidates if not candidate.get("event_policy")]
    for i, row in enumerate(rows):
        if document["lines"][i]["mode"] == "timed":
            continue
        end = rows[i + 1]["raw_time"] if i + 1 < len(rows) else row["end_ms"] * 100
        local = [e for e in original if row["raw_time"] <= e["raw_time"] < end]
        if any(e["branch"] != 0 for e in local):
            continue
        successes = {}
        for slot in sorted({e["params"][0] for e in local}):
            if not performers.get(slot):
                continue
            track = [e for e in original if e["params"][0] == slot]
            normalized_track = [e for e in normalized if e["params"][0] == slot]
            for start, stop in mouth_event_model.isolated_episodes(track, row["raw_time"], end):
                events = [e for e in track if start <= e["raw_time"] < stop]
                for trial_profile, candidate in profiles:
                    if any(e["params"][2] not in set(trial_profile) | {8, 28} for e in events):
                        continue
                    compiled, detail = compile_track({**row, "_selection_start": start}, readings[i + 1],
                        track, stop, True, trial_profile, normalized_track)
                    classes = detail.get("expected_classes", "")
                    if compiled["mode"] != "timed" or len(classes) < 8 or len(set(classes)) < 3:
                        continue
                    covered = {j for span in compiled["spans"] for j in range(span["start"], span["start"] + span["length"])}
                    cursor, complete = 0, True
                    for char in row["text"]:
                        complete = complete and (cursor in covered or char in fmt.DECORATIONS)
                        cursor += fmt.utf16_length(char)
                    if not complete:
                        continue
                    detail.update(isolated_episode={"start_raw": start, "end_raw": stop,
                        "basis": "本行全部唱法仅在一个长中性间隔隔离段内匹配；段外事件未关联本行，不宣称其声学身份"},
                        selected_slot=slot, candidate=True, published=True)
                    if candidate:
                        detail["conditional_profile"] = candidate
                    successes[json.dumps(compiled, ensure_ascii=False, sort_keys=True)] = (compiled, detail)
        if len(successes) == 1:
            compiled, detail = next(iter(successes.values()))
            detail.setdefault("prior_reason", evidence_rows[i]["reason"])
            evidence_rows[i].update(detail)
            document["lines"][i] = compiled
        elif successes:
            evidence_rows[i]["episode_rejection"] = "多个隔离段都能完整匹配但时间不同，保持回退"


def build(cache: Path, output: Path, allow_proxy: bool = False, allow_group: bool = False) -> dict:
    """统一处理显式单曲的所有行，生成确定性审计和可回退时间旁路，不写入游戏。"""
    timeline = json.loads(cache.read_text(encoding="utf-8"))
    profile, ignored, conditional_profiles = dict(PROFILE), {28}, []
    profile_path = cache.parent / "mouth-profiles.json"
    if profile_path.exists():
        learned = json.loads(profile_path.read_text(encoding="utf-8-sig"))
        if learned.get("schema_version") != 1 or learned.get("algorithm") != "cross-pv-consistent-v1":
            raise ValueError("口型编号候选格式或算法版本不支持。")
        chosen = {**learned["mapping"], **learned.get("per_pv_mapping", {}).get(str(timeline["pv_id"]), {})}
        for code, vowel in chosen.items():
            code = int(code)
            if code < 0 or code in {8, 28} or vowel not in {"a", "i", "e", "o"} or (code in PROFILE and PROFILE[code] != vowel):
                raise ValueError("口型候选覆盖了既有含义或包含无效类别。")
            profile[code] = vowel
        ignored = {8, 28}
        conditional_profiles = learned.get("conditional_per_pv_profiles", {}).get(str(timeline["pv_id"]), [])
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
    original_mouths = [command for command in commands if command["name"] == "MOUTH_ANIM"]
    mouths, update_evidence = mouth_event_model.normalize_updates(original_mouths)
    profile_ok = bool(mouths) and not any(command["name"] in {"EDIT_MOUTH", "EDIT_MOUTH_ANIM"} for command in commands)
    _, performers, _ = source_reader.read_performers([Path(path) for path in timeline["source"]["pv_db"]], timeline["pv_id"])
    profile_ok = profile_ok and all(a["raw_time"] <= b["raw_time"] for a, b in zip(mouths, mouths[1:]))
    document = {"schema_version": 2, "pv_id": timeline["pv_id"], "algorithm": ALGORITHM,
                "srt_sha256": fmt.checksum(cache.with_suffix(".srt")), "ruby_sha256": fmt.checksum(ruby_path), "lines": []}
    evidence_rows = []
    for number, row in enumerate(rows, 1):
        next_raw = min((item["raw_time"] for item in timeline["lines"] if item["raw_time"] > row["raw_time"]), default=row["end_ms"] * 100)
        audit_row = by_index.get(number)
        if audit_row is None:
            raise ValueError("读音审计遗漏有效歌词行。")
        local = [m for m in original_mouths if row["raw_time"] <= m["raw_time"] < next_raw]
        # 只按本行活动槽验证编号族；其他行的未知姿态不应撤掉本行已有完整证据。
        slots = sorted({m["params"][0] for m in local if m["params"][2] not in ignored})
        profile_reason = None
        if not profile_ok or any(m["branch"] != 0 for m in local):
            profile_reason = "unsupported_branch_or_edit_mouth"
        elif not slots:
            profile_reason = "multiple_or_no_active_mouth_tracks"
        attempts = []
        for slot in slots or [None]:
            track = [m for m in original_mouths if m["params"][0] == slot]
            normalized_track = [m for m in mouths if m["params"][0] == slot]
            compiled, evidence = compile_track(row, audit_row, track, next_raw, allow_group, profile, normalized_track)
            failure = profile_reason
            if slot is not None and not performers.get(slot):
                failure = failure or "unknown_performer_slot"
            if any(m["params"][2] not in set(profile) | ignored for m in local if m["params"][0] == slot):
                failure = failure or "unsupported_mouth_profile_in_line"
            if failure:
                compiled.update(mode="fallback", spans=[], rubies=[])
                evidence["reason"] = failure
            attempts.append((slot, compiled, evidence))
        successes = [item for item in attempts if item[1]["mode"] == "timed"]
        selected = successes[0] if successes else attempts[0]
        if len(slots) > 1:
            if len(successes) == 1:
                classes = successes[0][2].get("expected_classes", "")
                if len(classes) < 8 or len(set(classes)) < 3:
                    profile_reason = "insufficient_multitrack_lyric_evidence"
            elif len(successes) > 1:
                if any(item[1] != successes[0][1] for item in successes[1:]):
                    profile_reason = "ambiguous_matching_mouth_tracks"
            else:
                profile_reason = "no_matching_mouth_track"
        slot, compiled, evidence = selected
        evidence["track_attempts"] = [{"slot": s, "reason": d["reason"], "matched": c["mode"] == "timed",
            "normal_vowels": len(d.get("expected_classes", "")),
            "raw_events": sum(m["params"][0] == s and m["params"][2] not in ignored for m in local),
            "normalized_events": sum(m["params"][0] == s and m["params"][2] not in ignored
                and row["raw_time"] <= m["raw_time"] < next_raw for m in mouths),
            "unknown_codes": sorted({m["params"][2] for m in local if m["params"][0] == s
                                      and m["params"][2] not in set(profile) | ignored})} for s,c,d in attempts]
        if profile_reason:
            compiled.update(mode="fallback", spans=[], rubies=[])
            evidence["reason"] = profile_reason
        evidence["selected_slot"] = slot if compiled["mode"] == "timed" else None
        if compiled["mode"] == "timed":
            # 原歌词明示的括号读音与底字唱同一份音，不把括号假名再当成新唱词。
            for segment in evidence["segments"]:
                explicit = segment.get("explicit_reading")
                if not explicit:
                    continue
                end = segment["start"]+segment["length"]
                alias = re.match(r"[（(]([ぁ-ゖァ-ヺー]+)[）)]", row["text"][end:])
                if alias and reading.phonetic_key(reading.hira(alias[1])) == reading.phonetic_key(explicit):
                    for span in compiled["spans"]:
                        if span["start"] == fmt.utf16_length(row["text"][:segment["start"]]) and span["length"] == fmt.utf16_length(segment["text"]):
                            span["length"] += fmt.utf16_length(alias[0]); span["granularity"] = "group"
                            evidence.setdefault("display_aliases", []).append({"base": segment["text"], "alias": alias[0]})
            covered = {i for span in compiled["spans"] for i in range(span["start"], span["start"]+span["length"])}
            position = 0
            for character in row["text"]:
                if position not in covered and character not in fmt.DECORATIONS:
                    compiled.update(mode="fallback", spans=[], rubies=[])
                    evidence["reason"] = "unmapped_display_text"
                    break
                position += fmt.utf16_length(character)
        evidence["active_slots"] = slots
        evidence["slot_identities"] = {str(slot): performers.get(slot, "") for slot in slots}
        candidate = compiled["mode"] == "timed"
        document["lines"].append(compiled)
        evidence_rows.append({"line": number, "lyric_id": row["lyric_id"], "text": row["text"],
                              "candidate": candidate, "published": compiled["mode"] == "timed", **evidence})
    if allow_group and profile_ok:
        recover_adjacent_tails(rows, by_index, document, evidence_rows, original_mouths, mouths, profile, performers)
        recover_leading_mouths(rows, by_index, document, evidence_rows, original_mouths, mouths, profile, performers)
        retry_conditional_profiles(rows, by_index, document, evidence_rows, original_mouths, mouths, profile, conditional_profiles, performers)
        retry_isolated_episodes(rows, by_index, document, evidence_rows, original_mouths, mouths, profile, conditional_profiles, performers)
        shared_readings = {index: {**row, "_allow_shared_runs": True} for index, row in by_index.items()}
        retry_conditional_profiles(rows, shared_readings, document, evidence_rows, original_mouths, mouths, profile,
                                   [{"mapping": {}}] + conditional_profiles, performers, True)
        recover_three_line_windows(rows, by_index, document, evidence_rows, original_mouths, mouths, profile, performers)
        retry_long_e_pronunciations(rows, by_index, document, evidence_rows, original_mouths, mouths, profile, conditional_profiles, performers)
        if any(r.get("mouth_lead") for r in evidence_rows):
            document["schema_version"] = 3
    if allow_group and not any(c["name"] in {"EDIT_MOUTH", "EDIT_MOUTH_ANIM"} for c in commands):
        recover_branch_consensus(rows, by_index, document, evidence_rows, original_mouths, profile, performers)
    for compiled, evidence in zip(document["lines"], evidence_rows):
        evidence["candidate"] = compiled["mode"] == "timed"
        if not allow_proxy:
            compiled.update(mode="fallback", spans=[], rubies=[])
        evidence["published"] = compiled["mode"] == "timed"
    audit = {"schema_version": 1, "pv_id": timeline["pv_id"], "algorithm": ALGORITHM, "profile": "official-24-25-31-32-experimental",
             "allow_mouth_proxy": allow_proxy, "allow_group_proxy": allow_group,
             "precision": {"storage_ms": 1, "raw_unit_ms": 0.01, "measured_vocal_error_ms": None,
                "basis": "动画命令代理时段；未验证真实发声起止，28不当作真实静音"},
             "inputs": {"cache": source_reader.digest(cache), "srt": source_reader.digest(cache.with_suffix('.srt')),
                        "ruby": source_reader.digest(ruby_path), "reading_audit": source_reader.digest(audit_path),
                        "dsc": source_reader.digest(Path(timeline["source"]["dsc"])),
                        "event_model": source_reader.digest(Path(mouth_event_model.__file__)),
                        "reading_model": source_reader.digest(Path(reading.__file__)),
                        "generator": source_reader.digest(Path(__file__))},
             "line_count": len(rows), "candidate_lines": sum(row["candidate"] for row in evidence_rows),
             "published_lines": sum(row["mode"] == "timed" for row in document["lines"]),
             "reason_counts": dict(Counter(row["reason"] for row in evidence_rows)), "lines": evidence_rows,
             "runtime": document}
    audit["animation_updates"] = {"original_events": len(original_mouths), "articulation_events": len(mouths),
                                  "policies": update_evidence}
    if profile_path.exists():
        audit["inputs"]["mouth_profile"] = source_reader.digest(profile_path)
        audit["profile"] = "cross-pv-consistent-v1-experimental"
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
    # 词组代理参数：促音/拨音及多路径仅合组，不宣称恢复组内逐字边界。
    parser.add_argument("--allow-group-proxy", action="store_true", help="允许非元音合组代理，仍需明确启用口型代理。")
    args = parser.parse_args()
    try:
        audit = build(args.cache, args.output_dir, args.allow_mouth_proxy, args.allow_group_proxy)
    except (OSError, ValueError, KeyError) as error:
        print(f"字级生成失败：{error}", file=sys.stderr)
        return 1
    print(f"字级生成完成：PV{audit['pv_id']:03d}，{audit['line_count']}行，候选{audit['candidate_lines']}行，实验发布{audit['published_lines']}行。")
    print("时间存储单位为1毫秒；真实发声误差尚未验证，未解行继续整句渐变。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
