#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从实际生产验证缓存重生三条路线覆盖，固定入口保留历史且不相加。"""
import csv
from pathlib import Path
import shutil
import sys
import time
import uuid

from milikara_bridge import ROOT, WORK, digest, read, save
from summarize_character_timing import summarize as summarize_a


# 缓存目录与路线参数：直接回读真正的TSV，不用上游coverage字段。
def scan(cache: Path, route: str) -> dict:
    """核对SRT/Ruby哈希、实际行数和可用句号。"""
    records = []
    for path in sorted(cache.glob("PV*.timing.tsv")):
        rows = [line.split("\t") for line in path.read_text(encoding="utf-8").splitlines()]
        meta = rows[0]
        prefix = path.name.removesuffix(".timing.tsv")
        if meta[0] != "META" or meta[6] != digest(cache / (prefix + ".srt")) or meta[7] != digest(cache / (prefix + ".ruby.tsv")):
            raise ValueError("覆盖统计遇到失配文件：" + str(path))
        lines = [r for r in rows if r[0] == "LINE"]
        if len(lines) != int(meta[3]):
            raise ValueError("覆盖统计行数失配")
        timed = [int(r[1]) for r in lines if r[4] == "timed"]
        records.append({"pv_id": int(meta[2]), "lines": len(lines), "timed": len(timed), "timed_rows": timed,
                        "source_sha256": digest(path), "route": route})
    records.sort(key=lambda row: row["pv_id"])
    return {"songs": len(records), "songs_with_any": sum(r["timed"] > 0 for r in records),
            "lines": sum(r["lines"] for r in records), "timed": sum(r["timed"] for r in records),
            "precision_verified_lines": 0, "records": records, "cache": str(cache.resolve())}


def summarize() -> dict:
    """在同一批统计中分别列出原A、原B和MiliKara，不覆盖旧缓存。"""
    fixed = ROOT / "artifacts/v3-library"
    batch = WORK / "coverage" / (time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6])
    a_cache = ROOT / "artifacts/v3-iteration-3/export/cache"
    b_cache = ROOT / "artifacts/audio-plan-b-display-20261026/game-preview/cache"
    a = summarize_a(a_cache, batch)
    routes = {"A口型": scan(a_cache, "A口型"), "B音频": scan(b_cache, "B音频"),
              "MiliKara": scan(WORK / "candidate/cache", "MiliKara")}
    if (a["curves"], a["lines"], a["timed"]) != (routes["A口型"]["songs"], routes["A口型"]["lines"], routes["A口型"]["timed"]):
        raise ValueError("A审计与实际TSV数量不同")
    for expected, actual in zip(a["records"], routes["A口型"]["records"], strict=True):
        if expected["pv_id"] != actual["pv_id"] or expected["timed_rows"] != actual["timed_rows"]:
            raise ValueError("A审计与实际可用句号不同")
    with (WORK / "display-audit.tsv").open(encoding="utf-8-sig", newline="") as stream:
        display = list(csv.DictReader(stream, delimiter="\t"))
    for row in routes["MiliKara"]["records"]:
        selected = [r for r in display if int(r["曲号"]) == row["pv_id"]]
        if len(selected) != row["lines"] or sum(int(r["原始逐字"]) for r in selected) != row["timed"]:
            raise ValueError("MiliKara实际生产审计与TSV不同")
        row["display_timed"] = sum(int(r["显示逐字"]) for r in selected)
        row["capacity_fallback"] = sum(int(r["容量降级"]) for r in selected)
    validation = read(WORK / "production-validation.json")
    for record in routes["MiliKara"]["records"]:
        if validation["files"][f"PV{record['pv_id']:03d}.timing.tsv"] != record["source_sha256"]:
            raise ValueError("MiliKara候选不是本轮生产验证的文件")
    deployed_files = {}
    if (WORK / "deployment.json").exists():
        for record in read(WORK / "deployment.json")["files"]:
            deployed_files[record["relative"].replace("\\", "/")] = record
    for record in routes["MiliKara"]["records"]:
        deployed_record = deployed_files.get(f"lyrics/PV{record['pv_id']:03d}.timing.milikara.tsv")
        record["candidate_deployed"] = bool(deployed_record and deployed_record["hash"].lower() == record["source_sha256"]
                                            and Path(deployed_record["target"]).exists()
                                            and digest(Path(deployed_record["target"])) == record["source_sha256"])
    a["routes"] = routes
    a["generated_batch"] = str(batch.resolve())
    a["production_verification"] = str((WORK / "production-validation.json").resolve())
    save(batch / "coverage.json", a)
    base_text = (batch / "coverage.md").read_text(encoding="utf-8")
    summary = ["# 本轮独立路线覆盖（2026-10-27）", "", "路线分别统计，不能相加；至少一行可用不代表整曲支持。下面均为候选可表示性，声音精度确认仍为0行。", "",
               "| 路线 | 曲数 | 至少一行 | 可表示/总行 | 状态 |", "|---|---:|---:|---:|---|"]
    deployed = all(r["candidate_deployed"] for r in routes["MiliKara"]["records"])
    for name, route in routes.items():
        status = "原已部署基线保持" if name != "MiliKara" else "独立候选已部署，开关可选；待实机" if deployed else "生产已验证候选，未部署"
        summary.append(f"| {name} | {route['songs']} | {route['songs_with_any']} | {route['timed']}/{route['lines']} | {status} |")
    summary += ["", "MiliKara逐曲实际生产结果：", "", "|PVID|可表示/总行|实际逐字显示|容量降级|可用句号|", "|---|---:|---:|---:|---|"]
    for row in routes["MiliKara"]["records"]:
        summary.append(f"|{row['pv_id']}|{row['timed']}/{row['lines']}|{row['display_timed']}|{row['capacity_fallback']}|{','.join(map(str,row['timed_rows']))}|")
    summary += ["", "MiliKara保留自动、人工、长音、尾音和混合来源；本轮测试性人工偏移已恢复，历史另存。B实际逐字显示基线8314行，253行容量降级；原始可加载8567不等于全部逐字显示。", "", base_text]
    (batch / "coverage.md").write_text("\n".join(summary), encoding="utf-8")
    with (batch / "coverage.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["路线", "PVID", "总行", "可表示行", "可用句号", "实际逐字显示", "容量降级", "候选已部署", "精度确认行", "SHA256"])
        for name, route in routes.items():
            for row in route["records"]:
                writer.writerow([name, row["pv_id"], row["lines"], row["timed"], ",".join(map(str,row["timed_rows"])), row.get("display_timed", ""), row.get("capacity_fallback", ""), row.get("candidate_deployed", "原已部署基线"), 0, row["source_sha256"]])
    history = fixed / "history" / ("before-milikara-" + batch.name)
    history.mkdir(parents=True)
    for suffix in ("md", "json", "csv"):
        path = fixed / ("coverage." + suffix)
        shutil.copy2(path, history / path.name)
        shutil.copy2(batch / path.name, path)
    print("固定覆盖表已重生：A、B、MiliKara分别列出，历史报告已保留。")
    return a


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    summarize()
