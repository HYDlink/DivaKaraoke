#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从已校验缓存学习口型编号候选，以不同曲目交叉验证，不修改任何歌词。"""
from __future__ import annotations

from collections import Counter, defaultdict
from itertools import product
import json
from pathlib import Path
import sys

import build_character_timeline as generator
import build_singer_timeline as source
import mouth_event_model
from export_lyrics import ChineseArgumentParser


def strict_observations(units: list[dict], events: list[dict], pv_id: int, line: int) -> list[dict]:
    """只接受原有单轨、无非元音、等长同编号含义一致的严格训练证据。"""
    if (not events or len({m["params"][0] for m in events}) != 1
            or any(m["branch"] != 0 for m in events)
            or len(events) != len(units) or any(u["vowel"] is None or u.get("reading_basis") for u in units)):
        return []
    mapping = defaultdict(set)
    for unit, event in zip(units, events):
        mapping[event["params"][2]].add(unit["vowel"])
    if any(len(v) != 1 for v in mapping.values()):
        return []
    if any(k in generator.PROFILE and next(iter(v)) != generator.PROFILE[k] for k, v in mapping.items()):
        return []
    return [{"pv_id": pv_id, "line": line, "code": event["params"][2], "class": unit["vowel"]}
            for unit, event in zip(units, events)]


def learn_local_unknown_profiles(cases: list[dict], accepted: dict) -> tuple[dict, list[dict]]:
    """在充分已知锚点下枚举至多两个未知编号，要求本曲至少三句唯一且无冲突，不推广到别曲。"""
    base = {**generator.PROFILE, **{int(k): v for k, v in accepted.items()}}
    by_line = defaultdict(list)
    for case in cases:
        events, units = case["events"], case["units"]
        unknown = sorted({e["params"][2] for e in events} - set(base))
        anchors = [e for e in events if e["params"][2] in base]
        if (not 1 <= len(unknown) <= 2 or min(unknown) < 0
                or len(anchors) < 8 or len({base[e["params"][2]] for e in anchors}) < 3
                or any(u.get("reading_basis") for u in units)):
            continue
        for values in product(("a", "i", "e", "o"), repeat=len(unknown)):
            trial = dict(zip(unknown, values))
            profile = {**base, **trial}
            actual = "".join(profile[e["params"][2]] for e in events)
            if (generator.optional_mouth_alignment(units, actual) is not None
                    or generator.optional_mouth_alignment(units, actual, True) is not None):
                by_line[(case["pv_id"], case["line"])].append((trial, Counter(e["params"][2] for e in events)))
    votes = defaultdict(list)
    for (pv_id, line), solutions in by_line.items():
        codes = set.intersection(*(set(mapping) for mapping, _ in solutions))
        for code in codes:
            classes = {mapping[code] for mapping, _ in solutions}
            if len(classes) == 1:
                votes[(pv_id, code)].append({"line": line, "class": next(iter(classes)),
                                             "count": min(counts[code] for _, counts in solutions)})
    mapping, evidence = {}, []
    for (pv_id, code), rows in sorted(votes.items()):
        classes = {row["class"] for row in rows}
        if len(rows) >= 3 and sum(row["count"] for row in rows) >= 6 and len(classes) == 1:
            vowel = next(iter(classes))
            mapping.setdefault(str(pv_id), {})[str(code)] = vowel
            evidence.append({"pv_id": pv_id, "code": code, "class": vowel, "lines": [row["line"] for row in rows],
                             "votes": sum(row["count"] for row in rows),
                             "basis": "每句至少8个已知事件及3类锚点；全部音节完整消费；未知编号所有枚举路径类别唯一；本曲三句交叉复核"})
    return mapping, evidence


def learn(cache: Path, output: Path) -> dict:
    """仅采用长句、多元音、同编号内部一致的样本，按PVID奇偶隔离发现集与复核集。"""
    manifest = json.loads((cache / "export-manifest.json").read_text(encoding="utf-8"))
    observations, inputs, local_cases = [], [], []
    for entry in manifest["entries"]:
        path = cache / f"PV{entry['pv_id']:03d}.json"
        timeline = json.loads(path.read_text(encoding="utf-8-sig"))
        audit_path = path.with_suffix(".ruby.audit.json")
        audit = json.loads(audit_path.read_text(encoding="utf-8-sig"))
        commands, _, _ = source.read_commands(Path(timeline["source"]["dsc"]), Path(timeline["source"]["opcode_db"]))
        original_mouths = [c for c in commands if c["name"] == "MOUTH_ANIM"]
        mouths, _ = mouth_event_model.normalize_updates(original_mouths)
        rows = generator.read_srt_binding(path, timeline)
        reading_rows = {r["runtime_index"]: r for r in audit["rows"] if r.get("runtime_index")}
        inputs.append({"pv_id": entry["pv_id"], "cache": source.digest(path), "reading": source.digest(audit_path),
                       "dsc": source.digest(Path(timeline["source"]["dsc"]))})
        for number, row in enumerate(rows, 1):
            alignment = reading_rows[number].get("alignment", {})
            if alignment.get("status") != "aligned":
                continue
            units = []
            try:
                for segment in alignment["segments"]:
                    item = generator.unique_reading_choice(segment)
                    units.extend(generator.segment_units(segment, item))
            except ValueError:
                continue
            vowels = [u["vowel"] for u in units if u["vowel"] is not None]
            if len(vowels) < 8 or len(set(vowels)) < 3:
                continue
            end = min((r["raw_time"] for r in timeline["lines"] if r["raw_time"] > row["raw_time"]), default=row["end_ms"]*100)
            # 8/28只作为待复核的非元音动画类别排除，不标成真实静音。
            local = [m for m in mouths if row["raw_time"] <= m["raw_time"] < end and m["params"][2] not in {8, 28}]
            if not local or any(m["branch"] != 0 for m in local):
                continue
            for slot in sorted({m["params"][0] for m in local}):
                local_cases.append({"pv_id": int(entry["pv_id"]), "line": number, "units": units,
                                    "events": [m for m in local if m["params"][0] == slot],
                                    "track": [m for m in mouths if m["params"][0] == slot],
                                    "start_raw": row["raw_time"], "end_raw": end})
            # 原事件的严格证据优先，避免参数候选合并抹去已经成立的重复发音证据。
            raw_local = [m for m in original_mouths if row["raw_time"] <= m["raw_time"] < end
                         and m["params"][2] not in {8, 28}]
            strict = strict_observations(units, raw_local, int(entry["pv_id"]), number)
            observations.extend(strict or strict_observations(units, local, int(entry["pv_id"]), number))
    records, accepted = [], {}
    for code in sorted({o["code"] for o in observations}):
        folds = []
        for parity in (0, 1):
            selected = [o for o in observations if o["code"] == code and o["pv_id"] % 2 == parity]
            counts = Counter(o["class"] for o in selected)
            winner, count = counts.most_common(1)[0] if counts else (None, 0)
            folds.append({"votes": dict(counts), "count": len(selected), "curves": len({o["pv_id"] for o in selected}),
                          "winner": winner, "agreement": count/len(selected) if selected else 0})
        admitted = (all(f["count"] >= 8 and f["curves"] >= 2 and f["agreement"] >= .97 for f in folds)
                    and sum(f["count"] for f in folds) >= 25 and sum(f["curves"] for f in folds) >= 5
                    and folds[0]["winner"] == folds[1]["winner"])
        if admitted:
            accepted[str(code)] = folds[0]["winner"]
        records.append({"code": code, "accepted": admitted, "folds": folds})
    # 接近全局门槛的编号只作提案；必须在当前PV至少两行独立复核且无冲突，不能全库套用。
    proposals = {r["code"]: r["folds"][0]["winner"] for r in records if not r["accepted"]
                 and all(f["winner"] == r["folds"][0]["winner"] and f["agreement"] >= .95
                         and f["count"] >= 8 and f["curves"] >= 2 for f in r["folds"])
                 and sum(f["count"] for f in r["folds"]) >= 25 and sum(f["curves"] for f in r["folds"]) >= 5}
    # 含促音/拨音及动画连续更新的行也可以提供证据，但仅在四种替代类别中唯一可行时投票。
    seen = {(o["pv_id"], o["line"], o["code"]) for o in observations}
    strict_local = {}
    for pv_id in {o["pv_id"] for o in observations}:
        for code, vowel in proposals.items():
            selected = [o for o in observations if o["pv_id"] == pv_id and o["code"] == code]
            if (len(selected) >= 4 and len({o["line"] for o in selected}) >= 2
                    and all(o["class"] == vowel for o in selected)):
                strict_local[(pv_id, code)] = vowel
    bootstrap_count = 0
    base_profile = {**generator.PROFILE, **{int(k): v for k, v in accepted.items()}, **proposals}
    for case in local_cases:
        codes = {e["params"][2] for e in case["events"]}
        if codes - set(base_profile):
            continue
        for code in codes & set(proposals):
            if (case["pv_id"], case["line"], code) in seen or (case["pv_id"], code) in strict_local:
                continue
            feasible = []
            for vowel in ("a", "i", "e", "o"):
                profile = {**base_profile, code: vowel}
                actual = "".join(profile[e["params"][2]] for e in case["events"])
                aligned = generator.optional_mouth_alignment(case["units"], actual)
                if aligned is None:
                    aligned = generator.optional_mouth_alignment(case["units"], actual, True)
                if aligned is None:
                    bridges = mouth_event_model.transient_bridges(case["track"], profile, case["start_raw"], case["end_raw"])
                    removed = {b["index"] for b in bridges}
                    if removed:
                        actual = "".join(profile[e["params"][2]] for e in case["events"] if e["index"] not in removed)
                        aligned = generator.optional_mouth_alignment(case["units"], actual, True)
                if aligned is not None:
                    feasible.append(vowel)
            if len(feasible) == 1:
                for event in case["events"]:
                    if event["params"][2] == code:
                        observations.append({"pv_id": case["pv_id"], "line": case["line"], "code": code,
                                             "class": feasible[0], "basis": "含非元音的完整读音唯一类别复核"})
                bootstrap_count += 1
    per_pv, local_evidence = {}, []
    for pv_id in sorted({o["pv_id"] for o in observations}):
        local = [o for o in observations if o["pv_id"] == pv_id]
        mapping = {}
        for code, vowel in proposals.items():
            selected = [o for o in local if o["code"] == code
                        and ((pv_id, code) not in strict_local or "basis" not in o)]
            if (len(selected) >= 4 and len({o["line"] for o in selected}) >= 2
                    and all(o["class"] == vowel for o in selected)):
                mapping[str(code)] = vowel
                local_evidence.append({"pv_id": pv_id, "code": code, "class": vowel,
                                       "lines": sorted({o["line"] for o in selected}), "votes": len(selected)})
        if mapping:
            per_pv[str(pv_id)] = mapping
    unknown_mapping, unknown_evidence = learn_local_unknown_profiles(local_cases, accepted)
    for pv_id, mapping in unknown_mapping.items():
        target = per_pv.setdefault(pv_id, {})
        for code, vowel in mapping.items():
            if code not in target:
                target[code] = vowel
    local_evidence.extend(unknown_evidence)
    document = {"schema_version": 1, "algorithm": "cross-pv-consistent-v1", "mapping": accepted,
                "per_pv_mapping": per_pv, "per_pv_evidence": local_evidence,
                "bootstrap_cases": bootstrap_count, "learner": source.digest(Path(__file__)),
                "event_model": source.digest(Path(mouth_event_model.__file__)),
                "ignored_types": [8, 28], "evidence": records, "inputs": inputs,
                "qualification": "不同曲目上的元音类别一致性，不是声学误差或口型真实性测量"}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(document, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(f"口型候选学习完成：{len(inputs)}首、{len(observations)}条证据，{len(accepted)}个全局编号、{len(per_pv)}首局部复核。")
    return document


def main() -> int:
    """运行可重复的离线编号学习，结果只用于明确启用的代理时间生成。"""
    sys.stdout.reconfigure(encoding="utf-8")
    parser = ChineseArgumentParser(description="离线学习并交叉验证口型编号。", add_help=False)
    parser.add_argument("-h", "--help", action="help", help="显示帮助")
    # 输入目录参数：只消费已存在的成功缓存与来源，不自行解包。
    parser.add_argument("--cache-dir", type=Path, required=True, help="成功歌词缓存目录")
    # 输出结果文件参数：保存映射、分组复核计数和全部输入指纹。
    parser.add_argument("--output-file", type=Path, required=True, help="编号候选JSON输出文件")
    args = parser.parse_args()
    learn(args.cache_dir, args.output_file)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
