#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""比较真实声学对齐、留边变化和负例，不把稳定性或模型分数当成实际准确率。"""
import csv
import json
import math
from pathlib import Path
import statistics
import sys

from align_singing_benchmark import ChineseParser, digest, save


def percentile(values: list[float], fraction: float) -> float:
    """用最近秩统计误差分布，不对少量样本插值伪造精度。"""
    return sorted(values)[max(0, math.ceil(len(values) * fraction) - 1)]


def analyze(directory: Path, output: Path) -> dict:
    """核对完整实验并输出逐token稳定性、负例分数与假名时间表。"""
    experiment = json.loads((directory / "experiment.json").read_text(encoding="utf-8"))
    records, table = [], []
    for number in (1, 5, 23):
        paths = {name: directory / f"row{number:02d}-{name}.json" for name in ("vocal", "vocal_trim250", "accompaniment")}
        cases = {name: json.loads(path.read_text(encoding="utf-8")) for name, path in paths.items()}
        original, trimmed = cases["vocal"], cases["vocal_trim250"]
        if len(original["tokens"]) != len(trimmed["tokens"]) or any(a["token_id"] != b["token_id"] for a, b in zip(original["tokens"], trimmed["tokens"])):
            raise ValueError("留边比较的目标token不同，不能比较其对应边界。")
        changes = [{"token_index": index, "token": a.get("token", a["token_id"]), "boundary": key,
                    "difference_ms": abs(a[key] - b[key]), "original_ms": a[key], "trimmed_ms": b[key]}
                   for index, (a, b) in enumerate(zip(original["tokens"], trimmed["tokens"])) for key in ("start_ms", "end_ms")]
        values = [x["difference_ms"] for x in changes]
        records.append({"运行行": number, "正文": original["text"], "全部假名单元": len(original.get("kana_units", [])),
                        "人声平均token分数": original["mean_token_score"], "缩短留边人声分数": trimmed["mean_token_score"],
                        "伴奏平均token分数": cases["accompaniment"]["mean_token_score"],
                        "绝对边界变化中位毫秒": statistics.median(values), "P95毫秒": percentile(values, .95), "最大毫秒": max(values),
                        "最多变化位置": sorted(changes, key=lambda x: -x["difference_ms"])[:4],
                        "诊断": "存在大于100ms的留边敏感边界，不可直接发布" if max(values) > 100 else "留边变化较小，仍需独立听验，不等于声学误差通过",
                        "真实声学误差": None, "正式可用": False})
        for index, unit in enumerate(original.get("kana_units", []), 1):
            table.append([number, index, unit["kana"], unit["roman"], unit["start_ms"], unit["end_ms"],
                          unit.get("mouth_start_ms"), unit.get("mouth_end_ms"), "音频CTC实验候选，未听验边界"])
    seconds = sum(x["inference_seconds"] for x in experiment["cases"])
    duration = sum(x["audio_seconds"] for x in experiment["cases"])
    coverage_path = Path(__file__).resolve().parents[1] / "artifacts/v3-library/coverage.json"
    installed_count = json.loads(coverage_path.read_text(encoding="utf-8"))["timed"]
    result = {"状态": "实际模型实验通过，精度与自动拒绝尚未验收", "设备": experiment["device"], "线程数": experiment["threads"],
              "模型提交": experiment["model"]["revision"], "实验数": len(experiment["cases"]),
              "推理总秒数": seconds, "输入总秒数含对照": duration, "平均处理速度倍实时": duration / seconds,
              "测速口径": "只计短片段推理与强制路径；不含环境安装、下载、模型加载、批量读盘或游戏负载，不能据此外推全库总时长",
              "逐行": records, "分数含义": "给定目标路径上token后验均值，不是整句正确概率，不能直接换算准确率",
              "负例": [x for x in experiment["cases"] if x["case"] in {"silence", "wrong_lyrics", "accompaniment"}],
              "正式音频计时行": 0, "正式口型计时行": installed_count, "安装数据改变": False,
              "正式覆盖来源SHA256": digest(coverage_path),
              "证据指纹": {p.name: digest(p) for p in directory.glob("*.json")}}
    output.mkdir(parents=True, exist_ok=True)
    save(output / "analysis.json", result)
    with (output / "kana-candidates.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["运行行", "单元", "假名", "罗马字", "音频起点毫秒", "音频终点毫秒", "口型起点毫秒", "口型终点毫秒", "状态"])
        writer.writerows(table)
    report = ["# Dear首轮声学强制对齐实验", "", "状态：真实推理完成，正式音频计时0行。稳定性不等于声学准确率。", "",
              f"CPU四线程处理{duration:.3f}秒输入（含对照）共耗推理{seconds:.3f}秒，约{duration / seconds:.2f}倍实时；下载/加载/读盘不在此内。", "",
              "|运行行|假名单元|人声分数|伴奏分数|边界变化中位ms|最大ms|", "|---|---:|---:|---:|---:|---:|"]
    report += [f"|{r['运行行']}|{r['全部假名单元']}|{r['人声平均token分数']:.3f}|{r['伴奏平均token分数']:.3f}|{r['绝对边界变化中位毫秒']:.1f}|{r['最大毫秒']:.1f}|" for r in records]
    sensitive = [str(r["运行行"]) for r in records if r["最大毫秒"] > 100]
    report += ["", f"留边变化超过100ms的运行行：{'、'.join(sensitive) or '无'}。所有行仍需真实听验参考；100ms仅为敏感性诊断线，不是准确率承诺。伴奏、静音和错误歌词均能返回强制路径，必须校准拒绝机制，不能以有输出即通过。", "",
               "后续：先查漂移token是否位于片段边缘、长音或邻句；尝试连续相邻句与更完整上下文，保留所有音节和各版本边界。通过独立参考精度后再生成正文/Ruby正式时间。"]
    (output / "report.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"声学实验分析完成：{len(records)}句、{len(table)}个假名候选；正式音频计时仍为0行。")
    return result


def main() -> int:
    """接收实验与输出目录参数，生成中文分析和可复核CSV。"""
    sys.stdout.reconfigure(encoding="utf-8")
    parser = ChineseParser(description="分析音频对齐留边稳定性及负例。", add_help=False, usage="%(prog)s [选项]")
    parser._optionals.title = "选项"
    parser.add_argument("-h", "--help", action="help", help="显示帮助")
    # 输入目录参数：必须含真实运行生成的原始实验JSON。
    parser.add_argument("--experiment-dir", type=Path, required=True, help="声学实验结果目录")
    # 输出结果目录参数：保存中文分析、报告和假名候选CSV，不写入游戏。
    parser.add_argument("--output-dir", type=Path, required=True, help="分析结果输出目录")
    args = parser.parse_args()
    analyze(args.experiment_dir, args.output_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
