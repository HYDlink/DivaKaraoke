#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""汇总生产C++实际显示副本的全库顺序与短段审计，不改写声学原始数据。"""
import csv
import json
from pathlib import Path
import sys

from align_singing_benchmark import ChineseParser, digest, save


def report(audit: Path, cache: Path, output: Path) -> dict:
    """逐行核对独立生产审计，输出报告、明细和输入指纹，拒绝残留交叠。"""
    rows = list(csv.DictReader(audit.open(encoding="utf-8"), delimiter="\t"))
    grouped = {}
    for row in rows:
        row = {key: int(value) for key, value in row.items()}
        grouped.setdefault(row["曲号"], []).append(row)
    records, source_hashes = [], {}
    for pv, group in sorted(grouped.items()):
        path = cache / f"PV{pv:03d}.audio.audit.json"
        original = json.loads(path.read_text(encoding="utf-8"))["runtime"]["lines"]
        assert len(original) == len(group), f"PV{pv}审计行数不一致"
        intervals = []
        for source, checked in zip(original, group):
            assert source["line"] == checked["行号"]
            if source["mode"] == "timed":
                starts = [step["start_ms"] for span in source["spans"] for step in span["steps"]] + [r["start_ms"] for r in source["rubies"]]
                ends = [step["end_ms"] for span in source["spans"] for step in span["steps"]] + [r["end_ms"] for r in source["rubies"]]
                intervals.append((min(starts), max(ends)))
            else:
                intervals.append((source["start_ms"], source["end_ms"]))
        before = [i + 2 for i, (a, b) in enumerate(zip(intervals, intervals[1:])) if a[1] > b[0]]
        after = [b["行号"] for a, b in zip(group, group[1:]) if a["显示结束"] > b["显示开始"]]
        assert not after, f"PV{pv}仍有显示行交叠"
        source_hashes[f"PV{pv:03d}.timing.tsv"] = digest(cache / f"PV{pv:03d}.timing.tsv")
        records.append({"pv_id": pv, "lines": len(group), "raw_timed": sum(r["原始逐字"] for r in group),
                        "display_timed": sum(r["显示逐字"] for r in group), "overlap_before": before, "overlap_after": after,
                        "short_body": sum(r["正文短段"] for r in group), "short_ruby": sum(r["注音短段"] for r in group),
                        "adjusted_rows": [r["行号"] for r in group if r["调整"]], "capacity_rows": [r["行号"] for r in group if r["容量降级"]],
                        "timed_capacity_rows": [r["行号"] for r in group if r["容量降级"] and r["原始逐字"]],
                        "maximum_shift_ms": max(r["最大移动毫秒"] for r in group)})
    dear = next(r for r in records if r["pv_id"] == 45)
    assert not dear["adjusted_rows"] and dear["display_timed"] == 24, "Dear用户已验收基线发生变化"
    result = {"status": "生产C++全库显示顺序及逐段速度检查通过", "songs": len(records), "lines": len(rows),
              "raw_timed": sum(r["raw_timed"] for r in records), "display_timed": sum(r["display_timed"] for r in records),
              "overlap_before": sum(len(r["overlap_before"]) for r in records), "overlap_after": 0,
              "short_body_before": sum(r["short_body"] for r in records), "short_ruby_before": sum(r["short_ruby"] for r in records),
              "capacity_rows": sum(len(r["capacity_rows"]) for r in records), "timed_capacity_rows": sum(len(r["timed_capacity_rows"]) for r in records),
              "adjusted_rows": sum(len(r["adjusted_rows"]) for r in records), "dear_unchanged": True,
              "continuous_curve_validation": "生产C++对所有逐字显示行按60Hz及运动边界前后1ms检查倒退和扫描速度",
              "continuous_curve_validation": "生产C++对所有逐字显示行按60Hz及运动边界前后1ms检查倒退和扫描速度",
              "precision": "显示约束不等于声学重对齐；容量不足行连续整句显示，不计作满足逐字速度；声音需听验",
              "audit_sha256": digest(audit), "motion_audit_sha256": digest(Path(str(audit) + ".motions.tsv")), "source_hashes": source_hashes, "records": records}
    output.mkdir(parents=True, exist_ok=True)
    save(output / "display-coverage.json", result)
    text = ["# 方案B全库显示顺序与短段检查", "", f"{len(records)}首/{len(rows)}行；原始逐字候选{result['raw_timed']}行，受约束逐字显示{result['display_timed']}行。", "",
            f"相邻行交叠：{result['overlap_before']}→0；原正文短段{result['short_body_before']}，注音短段{result['short_ruby_before']}。",
            f"{result['timed_capacity_rows']}个原逐字候选因窗口容量不足降为连续整句，另有{result['capacity_rows']-result['timed_capacity_rows']}个原回退行需窗口修整；明确列出，不冒充逐字速度通过。", "",
            "仅在显示副本施加顺序和80ms/全宽字等效扫描下限，正文和注音共用单调时间映射；原始声学文件不改。未触发规则的行保持原时刻，Dear24行全部保持。显示修整不代表声音边界已正确，移动较大的行仍需听验。", "",
            "|PVID|原逐字候选|逐字显示|原交叠处|正文短段|注音短段|容量降级句号|调整句号|最大移动ms|", "|---|---:|---:|---:|---:|---:|---|---|---:|"]
    for r in records:
        text.append(f"|{r['pv_id']}|{r['raw_timed']}|{r['display_timed']}|{len(r['overlap_before'])}|{r['short_body']}|{r['short_ruby']}|{','.join(map(str,r['capacity_rows']))}|{','.join(map(str,r['adjusted_rows']))}|{r['maximum_shift_ms']}|")
    (output / "display-coverage.md").write_text("\n".join(text) + "\n", encoding="utf-8")
    with (output / "display-coverage.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream); writer.writerow(["曲号", "原始逐字候选", "逐字显示", "原交叠", "正文短段", "注音短段", "容量降级句号", "最大移动毫秒"])
        for r in records:
            writer.writerow([r["pv_id"], r["raw_timed"], r["display_timed"], len(r["overlap_before"]), r["short_body"], r["short_ruby"], ",".join(map(str, r["capacity_rows"])), r["maximum_shift_ms"]])
    print(f"全库显示审计完成：{len(records)}首，{result['overlap_before']}处交叠消除，Dear保持；{result['timed_capacity_rows']}行明确降级。")
    return result


def main() -> int:
    """指定生产审计、独立B缓存与输出报告目录，不执行模型推理。"""
    sys.stdout.reconfigure(encoding="utf-8")
    parser = ChineseParser(description="汇总全库生产显示审计。", add_help=False, usage="%(prog)s [选项]")
    parser._optionals.title = "选项"
    parser.add_argument("-h", "--help", action="help", help="显示帮助")
    # 输入审计参数：生产C++生成的实际显示时段，而非Python猜测的镜像算法。
    parser.add_argument("--audit", type=Path, required=True, help="生产逐行显示审计TSV")
    # 缓存参数：原B时间及声学审计，只读核对，不覆盖原时间。
    parser.add_argument("--cache-dir", type=Path, required=True, help="原B游戏候选缓存")
    # 输出结果目录参数：保存覆盖表、逐曲降级及来源哈希。
    parser.add_argument("--output-dir", type=Path, required=True, help="显示覆盖报告目录")
    args = parser.parse_args()
    report(args.audit, args.cache_dir, args.output_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
