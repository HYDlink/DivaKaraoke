#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""使用独立mss截取桌面PNG及采集时刻，不依赖Computer Use截图接口。"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time


def main() -> int:
    """按固定间隔保存原始桌面截图，记录采集时刻而不冒充游戏时钟。"""
    parser = argparse.ArgumentParser(description="独立桌面截图；图片是否正确需实际打开确认。")
    # 输出结果目录参数：保存PNG及截图清单，不覆盖已有采集批次。
    parser.add_argument("--output-dir", type=Path, required=True, help="PNG和截图清单的输出目录")
    # 显示器参数：0为整个虚拟桌面，1开始为mss枚举的单个显示器。
    parser.add_argument("--monitor", type=int, default=1, help="显示器序号，0表示整个桌面")
    # 数量参数：限制单次采集规模，避免意外持续采集。
    parser.add_argument("--count", type=int, default=1, help="截图数量，范围1到120")
    # 间隔参数：使用单调时钟调度，两帧之间的目标秒数。
    parser.add_argument("--interval", type=float, default=0.25, help="截图间隔秒数，最小0.02")
    # 延时参数：给外部游戏启动或界面操作预留时间，不发送任何输入。
    parser.add_argument("--start-delay", type=float, default=0, help="开始截图前等待的秒数，最大30")
    args = parser.parse_args()
    if not 1 <= args.count <= 120 or not 0.02 <= args.interval <= 30 or not 0 <= args.start_delay <= 30:
        parser.error("截图数量、间隔或开始延时超出允许范围")
    from mss import MSS
    from mss.tools import to_png

    args.output_dir.mkdir(parents=True, exist_ok=True)
    batch = args.output_dir / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    batch.mkdir()
    frames = []
    with MSS() as capture:
        monitors = capture.monitors
        if not 0 <= args.monitor < len(monitors):
            parser.error(f"显示器序号不存在；可用范围0到{len(monitors)-1}")
        time.sleep(args.start_delay)
        origin = time.perf_counter()
        for index in range(args.count):
            time.sleep(max(0, origin + index * args.interval - time.perf_counter()))
            before = datetime.now(timezone.utc).isoformat()
            started = time.perf_counter()
            frame = capture.grab(monitors[args.monitor])
            ended = time.perf_counter()
            path = batch / f"桌面-{index:03d}.png"
            to_png(frame.rgb, frame.size, output=str(path))
            frames.append({"文件": str(path.resolve()), "采集开始UTC": before,
                           "相对首帧秒": started-origin, "采集耗时秒": ended-started,
                           "尺寸": list(frame.size)})
    record = {"截图后端": "mss", "显示器列表": monitors, "所选显示器": args.monitor,
              "图片视觉确认": "尚未检查", "游戏时间依据": "无；仅记录桌面采集时刻", "帧": frames}
    (batch / "截图清单.json").write_text(json.dumps(record, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(f"已保存{len(frames)}张桌面PNG：{batch.resolve()}")
    print("请实际打开图片核对；保存成功不代表游戏画面捕获正确。")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"桌面截图失败：{type(error).__name__}；请检查桌面会话和显示器状态。", file=sys.stderr)
        raise SystemExit(1)
