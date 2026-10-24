#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从已校验缓存学习口型编号候选，以不同曲目交叉验证，不修改任何歌词。"""
from __future__ import annotations

from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

import build_character_timeline as generator
import build_singer_timeline as source
from export_lyrics import ChineseArgumentParser


def learn(cache: Path, output: Path) -> dict:
    """仅采用长句、多元音、同编号内部一致的样本，按PVID奇偶隔离发现集与复核集。"""
    manifest = json.loads((cache / "export-manifest.json").read_text(encoding="utf-8"))
    observations, inputs = [], []
    for entry in manifest["entries"]:
        path = cache / f"PV{entry['pv_id']:03d}.json"
        timeline = json.loads(path.read_text(encoding="utf-8-sig"))
        audit_path = path.with_suffix(".ruby.audit.json")
        audit = json.loads(audit_path.read_text(encoding="utf-8-sig"))
        commands, _, _ = source.read_commands(Path(timeline["source"]["dsc"]), Path(timeline["source"]["opcode_db"]))
        mouths = [c for c in commands if c["name"] == "MOUTH_ANIM"]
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
                    if len(segment["candidates"]) != 1:
                        raise ValueError("读音不唯一")
                    item = segment["candidates"][0]
                    units.extend(generator.parse_units(item["source_fragment"], item["source_start"]))
            except ValueError:
                continue
            if len(units) < 8 or any(u["vowel"] is None for u in units) or len({u["vowel"] for u in units}) < 3:
                continue
            end = min((r["raw_time"] for r in timeline["lines"] if r["raw_time"] > row["raw_time"]), default=row["end_ms"]*100)
            # 8/28只作为待复核的非元音动画类别排除，不标成真实静音。
            local = [m for m in mouths if row["raw_time"] <= m["raw_time"] < end and m["params"][2] not in {8, 28}]
            if len(local) != len(units) or len({m["params"][0] for m in local}) != 1 or any(m["branch"] != 0 for m in local):
                continue
            mapping = defaultdict(set)
            for unit, event in zip(units, local):
                mapping[event["params"][2]].add(unit["vowel"])
            if any(len(v) != 1 for v in mapping.values()):
                continue
            if any(k in generator.PROFILE and next(iter(v)) != generator.PROFILE[k] for k, v in mapping.items()):
                continue
            observations.extend({"pv_id": int(entry["pv_id"]), "line": number, "code": event["params"][2],
                                 "class": unit["vowel"]} for unit, event in zip(units, local))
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
    per_pv, local_evidence = {}, []
    for pv_id in sorted({o["pv_id"] for o in observations}):
        local = [o for o in observations if o["pv_id"] == pv_id]
        mapping = {}
        for code, vowel in proposals.items():
            selected = [o for o in local if o["code"] == code]
            if (len(selected) >= 4 and len({o["line"] for o in selected}) >= 2
                    and all(o["class"] == vowel for o in selected)):
                mapping[str(code)] = vowel
                local_evidence.append({"pv_id": pv_id, "code": code, "class": vowel,
                                       "lines": sorted({o["line"] for o in selected}), "votes": len(selected)})
        if mapping:
            per_pv[str(pv_id)] = mapping
    document = {"schema_version": 1, "algorithm": "cross-pv-consistent-v1", "mapping": accepted,
                "per_pv_mapping": per_pv, "per_pv_evidence": local_evidence,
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
