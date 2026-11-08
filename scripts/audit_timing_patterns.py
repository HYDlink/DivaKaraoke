#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""全库扫描跳变风险及来源失败，风险标记不冒充声学精度判定。"""
import csv
import json
from collections import Counter
from pathlib import Path
import sys

from align_singing_benchmark import ChineseParser, digest, save

ROOT = Path(__file__).resolve().parents[1]


def read_timing(path: Path) -> list[dict]:
    """读取既有UTF-8时间旁路的正文跨度，不涉及DSC解码或新提取。"""
    rows, spans = {}, {}
    for line in path.read_text(encoding="utf-8").splitlines():
        fields = line.split("\t")
        if fields[0] == "LINE":
            n = int(fields[1])
            rows[n] = {"line": n, "start": int(fields[2]), "end": int(fields[3]), "mode": fields[4], "text": fields[5], "spans": []}
        elif fields[0] == "SPAN":
            n, sid = map(int, fields[1:3])
            span = {"id": sid, "start": int(fields[3]), "length": int(fields[4]), "steps": []}
            spans[n, sid] = span
            rows[n]["spans"].append(span)
        elif fields[0] == "STEP":
            n, sid = map(int, fields[1:3])
            spans[n, sid]["steps"].append([int(x) for x in fields[4:9]])
    return list(rows.values())


def audit(cache: Path, display: Path, audio: Path, output: Path) -> dict:
    """结合生产显示时段扫描全库；仅标记可复现数学问题及待声学复核风险。"""
    motion = {}
    with Path(str(display) + ".motions.tsv").open(encoding="utf-8-sig") as stream:
        for r in csv.DictReader(stream, delimiter="\t"):
            if r["类型"] == "正文":
                motion[tuple(int(r[k]) for k in ("曲号", "行号", "跨度", "段号"))] = (int(r["显示开始"]), int(r["显示结束"]))
    findings, inputs = [], []
    count = 0
    for path in sorted(cache.glob("PV*.timing.tsv")):
        pv = int(path.stem.split(".")[0][2:])
        inputs.append({"file": str(path), "sha256": digest(path)})
        manifest = audio / "songs" / f"PV{pv:03d}" / "input-manifest.json"
        source = json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else {}
        unresolved = {r["line"]: r["reason"] for r in source.get("unresolved_rows", [])}
        for row in read_timing(path):
            count += 1
            flags, detail, movements = [], [], []
            if row["mode"] != "timed":
                flags.append("来源或导出回退")
                detail.append(unresolved.get(row["line"], "候选不满足导出合同，需核对逐行审计"))
            for span in row["spans"]:
                for index, (start, end, first, last, denominator) in enumerate(span["steps"], 1):
                    ds, de = motion.get((pv, row["line"], span["id"], index), (start, end))
                    distance = span["length"] * (last - first) / denominator
                    speed = distance / max(1, de - ds)
                    movements.append((ds, de, speed))
                    if speed * (1000 / 60) >= .2:
                        flags.append("显示短段高速")
                        detail.append(f"跨度{span['id']}段{index}：{de-ds}毫秒扫过{distance:.3f}个全宽字等效；这是风险阈值")
            for left, right in zip(row["spans"], row["spans"][1:]):
                if left["start"] + left["length"] < right["start"]:
                    flags.append("无声装饰跨越")
                    detail.append(f"跨度{left['id']}到{right['id']}之间有未计时装饰，须核查几何连续性")
            for a, b in zip(movements, movements[1:]):
                if 0 <= b[0] - a[1] <= 40 and min(a[2], b[2]) > 0 and max(a[2], b[2]) / min(a[2], b[2]) > 4:
                    flags.append("相邻速度突变")
            if movements:
                begin, end = movements[0][0], movements[-1][1]
                if begin < row["start"] - 250:
                    flags.append("起唱早于显示窗")
                if end - begin < .35 * (row["end"] - row["start"]) and row["end"] - row["start"] > 4000:
                    flags.append("长行短路径或重复歧义")
            if flags:
                findings.append({"pv_id": pv, "line": row["line"], "text": row["text"], "flags": sorted(set(flags)), "details": detail})
    totals = Counter(flag for r in findings for flag in r["flags"])
    result = {"state": "离线数学风险扫描，不能替代声音验收；未自动放宽对齐", "songs": len(inputs), "lines": count,
              "risk_lines": len(findings), "counts": dict(totals), "display_audit_sha256": digest(display), "inputs": inputs, "findings": findings}
    output.mkdir(parents=True, exist_ok=True)
    save(output / "audit.json", result)
    markdown = ["# 全库时间异常风险扫描", "", result["state"], "", f"扫描{len(inputs)}首、{count}行，标记{len(findings)}行。不同风险可能重叠。", "", "|风险|行数|", "|---|---:|"]
    markdown += [f"|{kind}|{number}|" for kind, number in totals.items()]
    markdown += ["", "## 用户典型样本", "", "|PVID|行|歌词|风险|", "|---|---:|---|---|"]
    markdown += [f"|{r['pv_id']}|{r['line']}|{r['text']}|{'；'.join(r['flags'])}|" for r in findings if r["pv_id"] in {45,49,91,255,261,438,612,809}]
    (output / "audit.md").write_text("\n".join(markdown) + "\n", encoding="utf-8")
    print(f"全库扫描完成：{len(inputs)}首、{count}行，{len(findings)}行风险已留档；不等同于全部错误。")
    return result


def main() -> None:
    """接收实际缓存和生产审计路径，输出可重复运行的全库异常清单。"""
    sys.stdout.reconfigure(encoding="utf-8")
    parser = ChineseParser(description="扫描全库跳变及来源问题。")
    # 缓存参数：读取本轮实际待检验的方案B旁路。
    parser.add_argument("--cache-dir", type=Path, default=ROOT / "artifacts/audio-plan-b-display-20261026/game-preview/cache", help="方案B缓存目录")
    # 显示审计参数：必须配套生产加载器生成的motions文件。
    parser.add_argument("--display-audit", type=Path, default=ROOT / "artifacts/visual-wipe-20261027/display-b.tsv", help="生产显示审计文件")
    # 音频来源参数：保留未进入推理的完整失败原因。
    parser.add_argument("--audio-dir", type=Path, default=ROOT / "artifacts/audio-plan-b", help="方案B原始音频结果目录")
    # 输出结果文件目录参数：保存中文报告及可供自动复核的JSON。
    parser.add_argument("--output-dir", type=Path, default=ROOT / "artifacts/timing-patterns-20261028", help="审计结果目录")
    args = parser.parse_args()
    audit(args.cache_dir, args.display_audit, args.audio_dir, args.output_dir)


if __name__ == "__main__":
    main()
