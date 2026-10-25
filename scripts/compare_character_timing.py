#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""逐行对照两版真实曲库，检查覆盖增量是否伴随旧成功行回退或时间漂移。"""
import json
from pathlib import Path
import sys

from export_lyrics import ChineseArgumentParser


def compare(baseline: Path, candidate: Path, output: Path) -> dict:
    """把整行运行数据逐项对照，输出可追溯增量、回退、变时及零覆盖优先名单。"""
    songs, lost, changed, gained = [], [], [], []
    for path in sorted(baseline.glob("PV*.timing.audit.json")):
        old = json.loads(path.read_text(encoding="utf-8-sig"))
        new = json.loads((candidate / path.name).read_text(encoding="utf-8-sig"))
        before, after = old["runtime"]["lines"], new["runtime"]["lines"]
        if len(before) != len(after) or old["pv_id"] != new["pv_id"]:
            raise ValueError(f"曲目或行数变化，不能直接对照：{path.name}")
        for a, b in zip(before, after):
            if (a["line"], a["text"], a["start_ms"], a["end_ms"]) != (b["line"], b["text"], b["start_ms"], b["end_ms"]):
                raise ValueError(f"歌词显示合同发生变化：{path.name} 第{a['line']}行")
            item = {"曲目": old["pv_id"], "行": a["line"], "正文": a["text"]}
            if a["mode"] == "timed":
                if b["mode"] != "timed":
                    lost.append(item)
                elif a != b:
                    changed.append(item)
            elif b["mode"] == "timed":
                gained.append(item)
        events = new.get("animation_updates", {})
        nearby = []
        for row in new["lines"]:
            if row["published"]:
                continue
            if any(track.get("normal_vowels", 0) >= 8 and any(.8 <= track.get(key, 0) / track["normal_vowels"] <= 1.25
                   for key in ("raw_events", "normalized_events")) for track in row.get("track_attempts", [])):
                nearby.append(row["line"])
        songs.append({"曲目": old["pv_id"], "行数": len(after), "原可用行": old["published_lines"],
                      "候选可用行": new["published_lines"], "原始口型事件": events.get("original_events", 0),
                      "参数候选事件": events.get("articulation_events", 0), "近数量未解行": nearby, "原因": new["reason_counts"]})
    priority = sorted([s for s in songs if s["原始口型事件"] >= 100 and s["候选可用行"] / max(s["行数"], 1) <= .1],
                      key=lambda s: (s["候选可用行"] > 0, -len(s["近数量未解行"]), -s["参数候选事件"] / max(s["行数"], 1)))
    report = {"状态": "通过" if not lost and not changed else "旧结果发生变化，禁止仅凭覆盖增加发布",
              "来源": {"基线": str(baseline.resolve()), "候选": str(candidate.resolve())},
              "曲目数": len(songs), "原有可用行": sum(s["原可用行"] for s in songs),
              "候选可用行": sum(s["候选可用行"] for s in songs),
              "候选有可用行曲目数": sum(s["候选可用行"] > 0 for s in songs),
              "新增": gained, "回退": lost, "变时或变粒度": changed,
              "低覆盖优先复核": priority, "逐曲": songs,
              "精度说明": "可用仅指完整读音匹配及运行数据可表示；未测真实声音误差，不代表全曲逐字精确"}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"曲库对照：{len(songs)}首，{report['原有可用行']}→{report['候选可用行']}行；新增{len(gained)}，回退{len(lost)}，变时或变粒度{len(changed)}。")
    return report


def main() -> int:
    """运行离线版本对照；旧结果改变时返回失败供发布流程阻断。"""
    sys.stdout.reconfigure(encoding="utf-8")
    parser = ChineseArgumentParser(description="对照两版逐字歌词曲库，不写入游戏。", add_help=False)
    parser.add_argument("-h", "--help", action="help", help="显示帮助")
    # 基线目录参数：上次交付或用户已验证的审计缓存。
    parser.add_argument("--baseline-dir", type=Path, required=True, help="原版本缓存目录")
    # 候选目录参数：本轮待验证的审计缓存。
    parser.add_argument("--candidate-dir", type=Path, required=True, help="新候选缓存目录")
    # 输出结果文件参数：保留每个新增、回退及时间变化的具体行。
    parser.add_argument("--output-file", type=Path, required=True, help="对照报告JSON输出路径")
    args = parser.parse_args()
    report = compare(args.baseline_dir, args.candidate_dir, args.output_file)
    return int(bool(report["回退"] or report["变时或变粒度"]))


if __name__ == "__main__":
    raise SystemExit(main())
