#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只补入原未匹配行，核对歌词绑定并保留全部原成功行及主动回退。"""
import copy
import json
from pathlib import Path
import shutil
import sys

import character_timing_format as fmt
from align_singing_benchmark import ChineseParser, digest, save
from run_audio_plan_b import ROOT


def merge(root: Path, stages: tuple[str, ...] = ("repair", "repair-partial", "context-windows", "context-partial"), audit_cache: Path | None = None) -> dict:
    """按声学门槛已通过的清单合并，不重新推理、不覆盖旧成功行。"""
    baseline = root / "installed-cache"
    output = root / "game-preview/cache"
    output.mkdir(parents=True, exist_ok=True)
    protected = {(49, n) for n in (1, 3, 23)} | {(55, n) for n in (18, 20, 22, 24)}
    selected = {}
    for stage in stages:
        directory = root / stage
        selection = json.loads((directory / "selection.json").read_text(encoding="utf-8"))
        for record in selection["accepted"]:
            pv, n = record["pv_id"], record["line"]
            key = pv, n
            if key in protected:
                raise ValueError("主动回退行没有独立首轮证据，禁止重新启用。")
            if key in selected:
                # 显式阶段顺序决定优先级，较宽上下文不覆盖已通过的较小窗口。
                continue
            song = directory / "songs" / f"PV{pv:03d}"
            path = Path(record["path"]) if "path" in record else song / f"row{n:02d}-compiled.json"
            manifest = Path(record.get("input_manifest", song / "input-manifest.json"))
            selected[key] = {**record, "stage": stage, "path": str(path), "input_manifest": str(manifest)}
    adopted, changed, preserved = [], [], 0
    for path in sorted(baseline.glob("PV*.timing.tsv")):
        prefix = path.name.split(".")[0]
        pv = int(prefix[2:])
        old_path = (audit_cache or ROOT / "artifacts/repeated-onset-20261028/game-preview/cache") / (prefix + ".audio.audit.json")
        old = json.loads(old_path.read_text(encoding="utf-8"))
        document = copy.deepcopy(old["runtime"])
        if fmt.serialize(document) != path.read_text(encoding="utf-8"):
            raise ValueError(f"{prefix}旧审计与冻结现场不符。")
        reasons = {r["line"]: r for r in old["lines"]}
        count = 0
        for index, row in enumerate(document["lines"]):
            key = pv, row["line"]
            if key not in selected:
                preserved += row["mode"] == "timed"
                continue
            if row["mode"] != "fallback":
                raise ValueError(f"{prefix}第{row['line']}行已成功，禁止替换。")
            evidence = selected[key]
            compiled = json.loads(Path(evidence["path"]).read_text(encoding="utf-8"))
            manifest = json.loads(Path(evidence["input_manifest"]).read_text(encoding="utf-8"))
            for suffix, field in ((".srt", "srt_sha256"), (".ruby.tsv", "ruby_sha256")):
                bindings = [value for name, value in manifest["inputs"].items() if Path(name).name == prefix + suffix]
                if bindings != [document[field]] or digest(baseline / (prefix + suffix)) != document[field]:
                    raise ValueError(f"{prefix}歌词或注音绑定发生变化。")
            if any(compiled[k] != row[k] for k in ("line", "text", "start_ms", "end_ms")) or compiled["mode"] != "timed":
                raise ValueError(f"{prefix}第{row['line']}行正文或显示窗不符。")
            document["lines"][index] = compiled
            reasons[row["line"]] = {"line": row["line"], "mode": "timed", "reason": "本轮完整读音与双留边声学候选；精度待验收", "evidence": evidence}
            adopted.append(evidence)
            count += 1
        for source in baseline.glob(prefix + ".*"):
            if source.suffix != ".json" or source.name.endswith(".ruby.audit.json"):
                shutil.copy2(source, output / source.name)
        (output / path.name).write_text(fmt.serialize(document), encoding="utf-8")
        save(output / (prefix + ".audio.audit.json"), {**old, "runtime": document, "lines": list(reasons.values())})
        if count:
            changed.append(pv)
        else:
            assert digest(path) == digest(output / path.name)
    if len(adopted) != len(selected):
        raise ValueError("有候选未对应冻结现场，未完成整合。")
    result = {"state": "候选缓存已整合，生产显示与声音尚待验证", "changed_songs": changed,
              "added_rows": len(adopted), "preserved_timed_rows": preserved, "protected_fallback_rows": sorted(protected), "adopted": adopted}
    save(root / "game-preview/patch-manifest.json", result)
    print(f"独立缓存整合完成：新增{len(adopted)}行，涉及{len(changed)}首，原{preserved}行时间保持。")
    return result


def main() -> None:
    """读取指定批次，生成可独立生产验证的完整候选缓存。"""
    sys.stdout.reconfigure(encoding="utf-8")
    parser = ChineseParser(description="整合B未匹配行修复候选。")
    # 输出结果根目录参数：包含冻结现场、四阶段证据及独立game-preview缓存。
    parser.add_argument("--artifact-dir", type=Path, default=ROOT / "artifacts/b-unmatched-20261101", help="本轮产物根目录")
    # 阶段参数：按显式优先顺序读取已通过的独立声学清单。
    parser.add_argument("--stages", default="repair,repair-partial,context-windows,context-partial", help="以逗号分隔的已验证阶段目录")
    # 基线审计参数：必须逐字节重建现场时间文件，不能拿旧批次覆盖新增成功行。
    parser.add_argument("--audit-cache", type=Path, help="与安装快照一致的基线审计缓存")
    args=parser.parse_args()
    merge(args.artifact_dir, tuple(args.stages.split(",")), args.audit_cache)


if __name__ == "__main__":
    main()
