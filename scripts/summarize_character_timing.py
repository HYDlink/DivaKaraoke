#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""汇总已生成的口型时间覆盖与拒绝原因，不改字幕、不推断声学精度。"""
from __future__ import annotations

from collections import Counter
import csv
import json
from pathlib import Path
import sys

import build_singer_timeline as source
from export_lyrics import ChineseArgumentParser


def summarize(cache: Path, output: Path) -> dict:
    """逐曲回读清单与审计，输出可追溯的覆盖报告，未知与多轨不当作未演唱。"""
    manifest = json.loads((cache / "export-manifest.json").read_text(encoding="utf-8"))
    records, reasons = [], Counter()
    for entry in manifest["entries"]:
        prefix = f"PV{entry['pv_id']:03d}"
        audit = json.loads((cache / (prefix+".timing.audit.json")).read_text(encoding="utf-8"))
        timeline = json.loads((cache / (prefix+".json")).read_text(encoding="utf-8"))
        title, _, _ = source.read_performers([Path(p) for p in timeline["source"]["pv_db"]], int(entry["pv_id"]))
        timed = [r for r in audit["lines"] if r["published"]]
        rejected = Counter(r["reason"] for r in audit["lines"] if not r["published"])
        reasons.update(rejected)
        records.append({"pv_id": int(entry["pv_id"]), "title": title, "lines": audit["line_count"],
                        "timed": len(timed), "grouped": sum(bool(r.get("groups")) for r in timed),
                        "display_tail": sum(bool(r.get("display_tail")) for r in timed),
                        "fallback": audit["line_count"]-len(timed), "reasons": dict(rejected),
                        "timed_rows": [r["line"] for r in timed]})
    records.sort(key=lambda r: r["pv_id"])
    result = {"status": "派生覆盖统计，不代表全曲声学验证", "curves": len(records),
              "curves_with_timing": sum(r["timed"] > 0 for r in records),
              "lines": sum(r["lines"] for r in records), "timed": sum(r["timed"] for r in records),
              "fallback_reasons": dict(reasons), "records": records}
    output.mkdir(parents=True, exist_ok=True)
    (output / "coverage.json").write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    with (output / "coverage.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["PVID", "曲名", "总行", "可用行", "词组合组行", "显示行尾行", "回退行", "可用句号"])
        for r in records:
            writer.writerow([r["pv_id"], r["title"], r["lines"], r["timed"], r["grouped"], r["display_tail"], r["fallback"], ",".join(map(str,r["timed_rows"]))])
    text = ["# 第三版逐曲时间覆盖", "", f"{result['curves']}首，{result['curves_with_timing']}首含可用行；{result['lines']}行中{result['timed']}行可用。",
            "", "可用行包含词组代理和显示行尾约束；两列可重叠。实际发声误差未测。0行不等于没唱，可能是缺事件、未知编号、多活动轨或读音未解。", "",
            "| PVID | 曲名 | 可用/总行 | 词组行 | 显示行尾行 | 可用句号 |", "|---|---|---:|---:|---:|---|"]
    for r in records:
        title = r["title"].replace("|", "／").replace("\n", " ")
        text.append(f"| {r['pv_id']} | {title} | {r['timed']}/{r['lines']} | {r['grouped']} | {r['display_tail']} | {','.join(map(str,r['timed_rows']))} |")
    (output / "coverage.md").write_text("\n".join(text)+"\n", encoding="utf-8")
    print(f"覆盖报告完成：{result['curves']}首，{result['curves_with_timing']}首/{result['timed']}行有时间数据。")
    return result


def main() -> int:
    """解析成功缓存和报告目录参数，生成中文可读汇总。"""
    sys.stdout.reconfigure(encoding="utf-8")
    parser = ChineseArgumentParser(description="统计逐字/词组时间覆盖。", add_help=False)
    parser.add_argument("-h", "--help", action="help", help="显示帮助")
    # 输入缓存目录参数：必须已有完整成功清单及时间审计。
    parser.add_argument("--cache-dir", type=Path, required=True, help="已生成逐字旁路的成功缓存目录")
    # 输出结果目录参数：保存JSON、CSV和Markdown覆盖报告。
    parser.add_argument("--output-dir", type=Path, required=True, help="覆盖报告的输出目录")
    args = parser.parse_args()
    summarize(args.cache_dir, args.output_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
