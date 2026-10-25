#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从方案B真实结果独立重核覆盖，补全结构回退曲分母，不与口型方案合计。"""
import csv
import json
from pathlib import Path
import shutil
import sys

from align_singing_benchmark import ChineseParser, save
from run_audio_plan_b import is_running


def summarize(root: Path, cache: Path, preview_directory: Path | None = None, display_report: Path | None = None) -> dict:
    """批处理退出后逐行回读原始候选，独立确认消费、单调时刻及正确总行数。"""
    lock = root / "run.lock"
    if lock.exists() and is_running(json.loads(lock.read_text(encoding="utf-8"))["pid"]):
        raise ValueError("批处理仍在运行，未覆盖其进度表。")
    live = json.loads((root / "coverage.json").read_text(encoding="utf-8"))
    preview_directory = preview_directory or root / "game-preview"
    preview_path = preview_directory / "preview-manifest.json"
    preview = json.loads(preview_path.read_text(encoding="utf-8")) if preview_path.exists() else {"records": [], "preview_lines": 0}
    preview_counts = {r["pv_id"]: r["preview_lines"] for r in preview["records"]}
    display = json.loads(display_report.read_text(encoding="utf-8")) if display_report else None
    display_counts = {r["pv_id"]: r for r in display["records"]} if display else {}
    entries = {int(e["pv_id"]): e for e in json.loads((cache / "export-manifest.json").read_text(encoding="utf-8"))["entries"]}
    records, errors = [], []
    for original in live["records"]:
        pv = original["pv_id"]
        song = {**original, "lines": entries[pv]["timing"]["lines"], "candidate_lines": 0, "candidate_rows": [], "sensitive_rows": [], "kana_units": 0}
        directory = root / "songs" / f"PV{pv:03d}"
        path = directory / "input-manifest.json"
        if path.exists():
            manifest = json.loads(path.read_text(encoding="utf-8"))
            for item in manifest["items"]:
                number = item["runtime_line"]
                try:
                    a, b = [json.loads((directory / "results" / f"row{number:02d}-{label}.json").read_text(encoding="utf-8")) for label in ("vocal", "vocal_trim250")]
                    units = a["kana_units"]
                    if [(u["kana"], u["roman"]) for u in units] != [(u["kana"], u["roman"]) for u in item["reading_units"]]:
                        raise ValueError("音节未完整对应，拒绝计入候选。")
                    if any(u["end_ms"] <= u["start_ms"] for u in units) or any(x["end_ms"] > y["start_ms"] + .001 for x, y in zip(units, units[1:])):
                        raise ValueError("假名时段不单调或为空。")
                    if len(a["tokens"]) != len(b["tokens"]) or any(x["token_id"] != y["token_id"] for x, y in zip(a["tokens"], b["tokens"])):
                        raise ValueError("留边比较的目标token不同。")
                    if any(u.get("mouth_start_ms") is not None or u.get("mouth_end_ms") is not None for u in units):
                        raise ValueError("方案B输入混入口型时刻，未计入独立候选。")
                    change = max(abs(x[k] - y[k]) for x, y in zip(a["tokens"], b["tokens"]) for k in ("start_ms", "end_ms"))
                    if change > 100:
                        song["sensitive_rows"].append(number)
                    song["candidate_lines"] += 1
                    song["candidate_rows"].append(number)
                    song["kana_units"] += len(units)
                except (OSError, KeyError, ValueError) as error:
                    errors.append({"pv_id": pv, "line": number, "reason": str(error)})
        song["game_preview_lines"] = preview_counts.get(pv, 0)
        if pv in display_counts:
            shown = display_counts[pv]
            song.update(display_timed_lines=shown["display_timed"], display_capacity_rows=shown["capacity_rows"],
                        display_adjusted_rows=shown["adjusted_rows"], display_overlap_after=shown["overlap_after"])
        records.append(song)
    result = {"scheme": "B", "status": "全批次结束，候选完整性已独立重核；准确率未验收", "planned_songs": live["planned_songs"],
              "processed_songs": len(records), "total_lines": sum(s["lines"] for s in records),
              "candidate_lines": sum(s["candidate_lines"] for s in records), "kana_units": sum(s["kana_units"] for s in records),
              "production_audio_lines": 0, "validation_errors": errors, "records": records,
              "game_preview_lines": preview["preview_lines"], "game_preview_deployed": (preview_directory / "deployment.json").exists(),
              "game_preview_directory": str(preview_directory.resolve()),
              "precision": "候选不等于准确；裁剪差不是声学误差；不与方案A相加"}
    if display:
        result["display_policy"] = {k: v for k, v in display.items() if k not in {"records", "source_hashes"}}
        result["display_report"] = str(display_report.resolve())
    history = root / "history/first-raw-batch"
    history.mkdir(parents=True, exist_ok=True)
    for suffix in ("json", "md", "csv"):
        p = root / ("coverage." + suffix)
        if p.exists() and not (history / p.name).exists():
            shutil.copy2(p, history / p.name)
    save(root / "coverage.json", result)
    lines = ["# 方案B：独立音频对齐覆盖表", "", f"已处理{len(records)}/{live['planned_songs']}首，{result['total_lines']}行中原始候选{result['candidate_lines']}行；游戏试验候选{preview['preview_lines']}行，声学精度验收0行。", "",
             f"游戏试验部署凭据：`{preview_directory.resolve() / 'deployment.json'}`；该文件存在且逐项核对后才表示已部署。可在Ctrl+G的Lyric面板切换A/B。", "",
             "本轮10首无原生独立人声已分别跑混合直配及估计人声；PV255试验用估计人声，其余9首用混合直配，两路原始记录均保留。Dear改用整曲连续路径；PV809整曲错位路径拒绝，保留逐句候选。短纯元音/促音的不确定内部界按组显示，不代表恢复单字声学精度。", "",
             "逐行完整性已独立重核；留边差>100ms仅为敏感性诊断，其余也未通过声学准确率验收。与方案A口型2533行独立，不能相加。", "",
             "|PVID|曲名|原始候选/总行|游戏试验行|留边敏感行|候选句号|状态|", "|---|---|---:|---:|---|---|---|"]
    for s in records:
        lines.append(f"|{s['pv_id']}|{s.get('title','').replace('|','／')}|{s['candidate_lines']}/{s['lines']}|{s['game_preview_lines']}|{','.join(map(str,s['sensitive_rows']))}|{','.join(map(str,s['candidate_rows']))}|{s['status']}|")
    if display:
        lines[3:3] = [f"生产显示检查：相邻行交叠{display['overlap_before']}→0；实际逐字显示{display['display_timed']}行，{display['timed_capacity_rows']}行因窗口不足连续整句显示；Dear24行保持。原始候选数不等于实际逐字显示数。", "", f"逐曲显示/降级明细：`{display_report.resolve().with_suffix('.md')}`。显示约束不代表声学边界重新识别。", ""]
    (root / "coverage.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    with (root / "coverage.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["PVID", "曲名", "总行", "原始候选", "游戏试验行", "留边敏感行", "候选句号", "状态"])
        for s in records:
            writer.writerow([s["pv_id"], s.get("title", ""), s["lines"], s["candidate_lines"], s["game_preview_lines"], ",".join(map(str,s["sensitive_rows"])), ",".join(map(str,s["candidate_rows"])), s["status"]])
    if display:
        with (root / "coverage.csv").open(encoding="utf-8-sig", newline="") as stream:
            csv_rows = list(csv.reader(stream))
        csv_rows[0] += ["实际逐字显示", "显示容量降级句号"]
        for csv_row, song in zip(csv_rows[1:], records):
            csv_row += [song.get("display_timed_lines", "未审计"), ",".join(map(str, song.get("display_capacity_rows", [])))]
        with (root / "coverage.csv").open("w", encoding="utf-8-sig", newline="") as stream:
            csv.writer(stream).writerows(csv_rows)
    print(f"方案B独立重核完成：{len(records)}首、{result['candidate_lines']}行原始候选；正式发布0行。")
    return result


def main() -> int:
    """提供批次结束后的独立覆盖统计命令。"""
    sys.stdout.reconfigure(encoding="utf-8")
    parser = ChineseParser(description="独立重核方案B覆盖。", add_help=False, usage="%(prog)s [选项]")
    parser._optionals.title = "选项"
    parser.add_argument("-h", "--help", action="help", help="显示帮助")
    # 输出目录参数：读取方案B结果并更新其独立覆盖表，保留原始表历史。
    parser.add_argument("--output-dir", type=Path, required=True, help="方案B产物目录")
    # 缓存参数：只用原缓存行数补全回退曲分母，不读取口型边界。
    parser.add_argument("--cache-dir", type=Path, required=True, help="原始成功歌词缓存")
    # 游戏候选目录参数：显式绑定本轮已加载验证的独立候选，不误读旧安装批次。
    parser.add_argument("--preview-dir", type=Path, help="本轮游戏试验目录")
    # 显示审计结果参数：区分原始可加载候选与实际保留逐字显示的行数。
    parser.add_argument("--display-report", type=Path, help="本轮生产显示覆盖JSON")
    args = parser.parse_args()
    summarize(args.output_dir, args.cache_dir, args.preview_dir, args.display_report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
