#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""合并已核实音乐时钟候选，保留未受影响曲目和全部原始证据。"""
import json
from pathlib import Path
import shutil
import sys

import character_timing_format as fmt
from align_singing_benchmark import ChineseParser, digest, save

ROOT = Path(__file__).resolve().parents[1]


def stable_tokens(directory: Path, number: int) -> float:
    """比较同一歌词两种完整声学路径，不把留边敏感性当真实误差。"""
    a, b = [json.loads((directory / f"row{number:02d}-{label}.json").read_text(encoding="utf-8")) for label in ("vocal", "vocal_trim250")]
    if [t["token"] for t in a["tokens"]] != [t["token"] for t in b["tokens"]]:
        raise ValueError("路径token不一致，不能选择候选。")
    return max(abs(x[k] - y[k]) for x, y in zip(a["tokens"], b["tokens"]) for k in ("start_ms", "end_ms"))


def prepare(root: Path, baseline: Path, output: Path) -> None:
    """只有DSC确认非零起点的曲目进入补丁，其余299首旁路逐字节保持。"""
    if output.exists():
        raise ValueError("输出目录已存在，拒绝覆盖本轮或历史缓存。")
    audit = json.loads((root / "audit.json").read_text(encoding="utf-8"))
    shutil.copytree(baseline, output)
    selections = []
    for pv in audit["nonzero"]:
        prefix = f"PV{pv:03d}"
        replacement = root / "export/cache" / (prefix + ".audio.audit.json")
        candidate = json.loads(replacement.read_text(encoding="utf-8"))
        document = candidate["runtime"]
        context_file = root / "continuous-export/cache" / (prefix + ".audio.audit.json")
        if context_file.exists():
            context = json.loads(context_file.read_text(encoding="utf-8"))["runtime"]
            for index, (old, new) in enumerate(zip(document["lines"], context["lines"])):
                if old["text"] != new["text"] or old["mode"] != "timed" or new["mode"] != "timed":
                    continue
                results = root / "continuous/songs" / prefix / "results"
                old_results = root / "recomputed/songs" / prefix / "results"
                old_change = stable_tokens(old_results, old["line"])
                new_change = stable_tokens(results, new["line"])
                first, last = new["spans"][0]["steps"][0]["start_ms"], new["spans"][-1]["steps"][-1]["end_ms"]
                # 仅在逐句路径不稳定、整曲完整路径稳定且符合原歌词窗时换用上下文证据。
                if old_change > 100 and new_change <= 100 and abs(first - old["start_ms"]) <= 250 and abs(last - old["end_ms"]) <= 500:
                    document["lines"][index] = new
                    selections.append({"pv_id": pv, "line": old["line"], "reason": "逐句留边敏感，完整整曲路径稳定且满足行窗", "crop_sensitivity_ms": old_change, "context_sensitivity_ms": new_change})
        target = output / (prefix + ".timing.tsv")
        target.write_text(fmt.serialize(document), encoding="utf-8")
        save(output / (prefix + ".audio.audit.json"), candidate)
    untouched = []
    for source in baseline.glob("PV*.timing.tsv"):
        pv = int(source.name[2:source.name.index(".")])
        if pv not in audit["nonzero"]:
            actual = digest(output / source.name)
            if actual != digest(source):
                raise ValueError("未受影响曲目的时间文件被改写。")
            untouched.append({"pv_id": pv, "sha256": actual})
    save(output.parent / "patch-manifest.json", {"state": "时钟修复候选，声音待验收", "changed_songs": audit["nonzero"], "unchanged": untouched, "context_selections": selections})
    print(f"时钟补丁候选已生成：修复{len(audit['nonzero'])}首，保持{len(untouched)}首，采用稳定整曲证据{len(selections)}行。")


def main() -> None:
    """输出独立合并缓存，禁止覆盖安装缓存或原始回归基线。"""
    sys.stdout.reconfigure(encoding="utf-8")
    parser = ChineseParser(description="准备自动时钟修复候选。")
    # 审计目录参数：包含真实DSC时钟、两种裁剪及整曲声学证据。
    parser.add_argument("--audit-dir", type=Path, default=ROOT / "artifacts/audio-clock-20261028", help="本轮时钟审计目录")
    # 基线参数：未受影响曲目的完整原缓存。
    parser.add_argument("--baseline", type=Path, default=ROOT / "artifacts/audio-plan-b-display-20261026/game-preview/cache", help="已安装B缓存基线")
    # 输出结果目录参数：仅新建完整候选缓存，不替换基线。
    parser.add_argument("--output-dir", type=Path, default=ROOT / "artifacts/timing-patterns-20261028/game-preview/cache", help="新候选缓存目录")
    args = parser.parse_args()
    prepare(args.audit_dir, args.baseline, args.output_dir)


if __name__ == "__main__":
    main()
