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


def learn_conditional_profiles(cases: list[dict], accepted: dict, per_pv: dict) -> dict:
    """全局映射作为首选，仅为本曲多句独立证明的不同编号含义生成失败后可试的条件候选。"""
    votes, constraints = defaultdict(list), defaultdict(list)
    for case in cases:
        pv_id = case["pv_id"]
        profile = {**generator.PROFILE, **{int(k): v for k, v in accepted.items()},
                   **{int(k): v for k, v in per_pv.get(str(pv_id), {}).items()}}
        events, units = case["events"], case["units"]
        codes = {e["params"][2] for e in events}
        if codes - set(profile) or any(u.get("reading_basis") for u in units):
            continue
        for code in codes - set(generator.PROFILE):
            anchors = [e for e in events if e["params"][2] != code]
            if len(anchors) < 8 or len({profile[e["params"][2]] for e in anchors}) < 3:
                continue
            feasible = []
            for vowel in ("a", "i", "e", "o"):
                trial = {**profile, code: vowel}
                actual = "".join(trial[e["params"][2]] for e in events)
                if (generator.optional_mouth_alignment(units, actual) is not None
                        or generator.optional_mouth_alignment(units, actual, True) is not None):
                    feasible.append(vowel)
            if feasible:
                constraints[(pv_id, code)].append(set(feasible))
            if len(feasible) == 1:
                votes[(pv_id, code)].append({"line": case["line"], "class": feasible[0],
                                             "count": sum(e["params"][2] == code for e in events)})
    result = {}
    for (pv_id, code), rows in sorted(votes.items()):
        # 同行不同槽不能重复计作独立证据；出现不同唯一类别即拒绝。
        classes = {row["class"] for row in rows}
        unique_rows = {row["line"]: row for row in rows}
        if len(classes) != 1 or len(unique_rows) < 3 or sum(r["count"] for r in unique_rows.values()) < 6:
            continue
        vowel = next(iter(classes))
        original = per_pv.get(str(pv_id), {}).get(str(code), accepted.get(str(code)))
        if vowel == original or any(vowel not in allowed for allowed in constraints[(pv_id, code)]):
            continue
        base = {**accepted, **per_pv.get(str(pv_id), {}), str(code): vowel}
        scoped = [case for case in cases if case["pv_id"] == pv_id]
        unknown, unknown_evidence = learn_local_unknown_profiles(scoped, base)
        mapping = {str(code): vowel, **unknown.get(str(pv_id), {})}
        result.setdefault(str(pv_id), []).append({"mapping": mapping,
            "evidence": {"code": code, "prior_class": original, "class": vowel,
                "validation_lines": sorted(unique_rows), "observations": sum(r["count"] for r in unique_rows.values()),
                "additional_unknown": unknown_evidence,
                "basis": "本曲至少三句、六次、八个其他编号事件/三类锚点；全部读音完整且四种替代类别中唯一；不覆盖原有成功结果"}})
    return result


def learn_zero_boundary_profiles(cases: list[dict], accepted: dict, per_pv: dict, policies: dict) -> dict:
    """归零事件仅作边界的编码须有本曲三句完整唱法复核；编号学习及事件策略只在该备选中联合使用。"""
    result = {}
    for pv_id, policy in policies.items():
        scoped = [case for case in cases if str(case["pv_id"]) == pv_id and not any(u.get("reading_basis") for u in case["units"])]
        base = {**accepted, **per_pv.get(pv_id, {})}
        unknown, unknown_evidence = learn_local_unknown_profiles(scoped, base)
        mapping = unknown.get(pv_id, {})
        profile = {**generator.PROFILE, **{int(k): v for k, v in base.items()}, **{int(k): v for k, v in mapping.items()}}
        matched = set()
        for case in scoped:
            if any(e["params"][2] not in profile for e in case["events"]):
                continue
            actual = "".join(profile[e["params"][2]] for e in case["events"])
            if (generator.optional_mouth_alignment(case["units"], actual) is not None
                    or generator.optional_mouth_alignment(case["units"], actual, True) is not None):
                matched.add(case["line"])
        if len(matched) >= 3:
            result[pv_id] = [{"mapping": mapping, "event_policy": "zero_as_boundary_candidate",
                "evidence": {"source_policy": policy, "validation_lines": sorted(matched),
                    "additional_unknown": unknown_evidence,
                    "basis": "本曲归零模式及至少三句全部正常音节独立复核；事件仍参与时段终点，不作为新发音；不改变原始首选"}}]
    return result


def learn_reused_pose_profiles(cases: list[dict], accepted: dict, per_pv: dict) -> dict:
    """同一姿态复用A/E须由等长普通音节的交错行分别证明，保留明确单值锚点，不任意扩张全局类别。"""
    grouped = defaultdict(list)
    for case in cases:
        units, events = case["units"], case["events"]
        if (len(units) < 12 or len(units) != len(events)
                or any(u["vowel"] is None or u.get("reading_basis") for u in units)):
            continue
        if any(e["params"][2] in generator.PROFILE and generator.PROFILE[e["params"][2]] != u["vowel"]
               for e, u in zip(events, units)):
            continue
        grouped[case["pv_id"]].append(case)
    result = {}
    for pv_id, rows in grouped.items():
        base = {**generator.PROFILE, **{int(k): v for k, v in accepted.items()},
                **{int(k): v for k, v in per_pv.get(str(pv_id), {}).items()}}
        folds = [defaultdict(Counter), defaultdict(Counter)]
        unique = {(row["line"], tuple(e["index"] for e in row["events"])): row for row in rows}
        # 按实际样本次序交错划分，避免歌词索引的奇偶与声部或分行方式重合；重复事件证据只计一次。
        partition = {line: index % 2 for index, line in enumerate(sorted({r["line"] for r in rows}))}
        seen_votes = set()
        for row in unique.values():
            for event, unit in zip(row["events"], row["units"]):
                key = (row["line"], event["index"], unit["vowel"])
                if key not in seen_votes:
                    folds[partition[row["line"]]][event["params"][2]][unit["vowel"]] += 1
                    seen_votes.add(key)
        mapping, ambiguous, valid = {}, {}, True
        for code in set(folds[0]) | set(folds[1]):
            counts = [folds[parity][code] for parity in (0, 1)]
            classes = set(counts[0]) | set(counts[1])
            if classes == {"a", "e"} and code not in generator.PROFILE:
                if any(set(c) != classes or min(c.values()) < 3 for c in counts):
                    valid = False; break
                ambiguous[str(code)] = ["a", "e"]
            elif len(classes) == 1:
                vowel = next(iter(classes))
                if base.get(code) != vowel:
                    if code in generator.PROFILE or any(c.get(vowel, 0) < 6 for c in counts):
                        valid = False; break
                    mapping[str(code)] = vowel
            else:
                valid = False; break
        if not valid or len(ambiguous) != 1 or len(mapping) > 1:
            continue
        profile = {**base, **{int(k): v for k, v in mapping.items()}, **{int(k): "ae" for k in ambiguous}}
        validation = [set(), set()]
        for row in unique.values():
            events, units = row["events"], row["units"]
            singles = [e for e in events if len(profile.get(e["params"][2], "")) == 1]
            original = [e for e in singles if profile[e["params"][2]] == base.get(e["params"][2])]
            if len(singles) < 8 or len({profile[e["params"][2]] for e in singles}) < 3 or len(original) < 4:
                continue
            if len({base[e["params"][2]] for e in original}) < 2:
                continue
            actual = tuple(profile[e["params"][2]] for e in events)
            if generator.optional_mouth_alignment(units, actual) is not None:
                validation[partition[row["line"]]].add(row["line"])
        if min(map(len, validation)) >= 2 and sum(map(len, validation)) >= 5:
            result[str(pv_id)] = [{"mapping": mapping, "allowed_classes": ambiguous,
                "evidence": {"validation_folds": [sorted(lines) for lines in validation],
                    "code_folds": [{str(k): dict(v) for k, v in fold.items()} for fold in folds],
                    "basis": "仅一类姿态在本曲复用A/E，两折类别集合完全相同、每类至少三次，合计至少五句且每折至少两句、每句八个单值锚点；最多一个单值编号替代；所有普通音节逐个完整对应"}}]
    return result


def learn(cache: Path, output: Path) -> dict:
    """仅采用长句、多元音、同编号内部一致的样本，按PVID奇偶隔离发现集与复核集。"""
    dependency_paths = [Path(__file__), Path(generator.__file__), Path(generator.fmt.__file__),
                        Path(mouth_event_model.__file__), Path(generator.reading.__file__)]
    dependency_hashes = {path: source.digest(path)["sha256"] for path in dependency_paths}
    manifest = json.loads((cache / "export-manifest.json").read_text(encoding="utf-8"))
    observations, inputs, local_cases, zero_cases, zero_policies = [], [], [], [], {}
    for entry in manifest["entries"]:
        path = cache / f"PV{entry['pv_id']:03d}.json"
        timeline = json.loads(path.read_text(encoding="utf-8-sig"))
        audit_path = path.with_suffix(".ruby.audit.json")
        audit = json.loads(audit_path.read_text(encoding="utf-8-sig"))
        commands, _, _ = source.read_commands(Path(timeline["source"]["dsc"]), Path(timeline["source"]["opcode_db"]))
        original_mouths = [c for c in commands if c["name"] == "MOUTH_ANIM"]
        mouths, _ = mouth_event_model.normalize_updates(original_mouths)
        zero_mouths, zero_policy = mouth_event_model.mark_zero_boundaries(mouths)
        if zero_policy:
            zero_policies[str(entry["pv_id"])] = zero_policy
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
            zero_local = [m for m in zero_mouths if row["raw_time"] <= m["raw_time"] < end]
            if zero_policy and any(m.get("_boundary_only_candidate") for m in zero_local):
                for slot in sorted({m["params"][0] for m in zero_local}):
                    events = [m for m in zero_local if m["params"][0] == slot and m["params"][2] not in {8, 28}
                              and not m.get("_boundary_only_candidate")]
                    zero_cases.append({"pv_id": int(entry["pv_id"]), "line": number, "units": units,
                        "events": events, "track": [m for m in zero_mouths if m["params"][0] == slot],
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
    conditional = learn_conditional_profiles(local_cases, accepted, per_pv)
    zero_profiles = learn_zero_boundary_profiles(zero_cases, accepted, per_pv, zero_policies)
    for pv_id, profiles in zero_profiles.items():
        conditional.setdefault(pv_id, []).extend(profiles)
    reused_profiles = learn_reused_pose_profiles(local_cases, accepted, per_pv)
    for pv_id, profiles in reused_profiles.items():
        conditional.setdefault(pv_id, []).extend(profiles)
    document = {"schema_version": 1, "algorithm": "cross-pv-consistent-v1", "mapping": accepted,
                "per_pv_mapping": per_pv, "per_pv_evidence": local_evidence,
                "conditional_per_pv_profiles": conditional,
                "bootstrap_cases": bootstrap_count, "learner": source.digest(Path(__file__)),
                "event_model": source.digest(Path(mouth_event_model.__file__)),
                "generator": source.digest(Path(generator.__file__)),
                "format_model": source.digest(Path(generator.fmt.__file__)),
                "reading_model": source.digest(Path(generator.reading.__file__)),
                "ignored_types": [8, 28], "evidence": records, "inputs": inputs,
                "qualification": "不同曲目上的元音类别一致性，不是声学误差或口型真实性测量"}
    if any(source.digest(path)["sha256"] != digest for path, digest in dependency_hashes.items()):
        raise ValueError("编号学习期间算法被另一任务修改，本轮模型未保存；请等修改完成后重跑。")
    for item in inputs:
        if any(source.digest(Path(item[key]["path"]))["sha256"] != item[key]["sha256"] for key in ("cache", "reading", "dsc")):
            raise ValueError("编号学习期间注音或来源被另一任务修改，本轮模型未保存；请重跑。")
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
