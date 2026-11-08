#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""检查真实生产60Hz连续PNG并生成带原音频的动画，保留逐帧像素审计。"""
import csv
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from PIL import Image

from align_singing_benchmark import ChineseParser, digest, save


def verify(directory: Path, audio: Path) -> dict:
    """逐帧检查两行已唱像素单调性，编码视频并核对全部解码帧；不代替听验。"""
    rows = list(csv.DictReader((directory / "frames.csv").open(encoding="utf-8")))
    images = sorted(directory.glob("frame-*.png"))
    if len(rows) != len(images) or len(images) < 3:
        raise ValueError("连续回放帧数不完整，不能作为动画验证。")
    starts = [int(r["time_ms"]) for r in rows]
    height=int(rows[0]["height"])
    if height not in {1080,2160} or any(int(r["height"])!=height for r in rows):
        raise ValueError("只接受同一实际1080p或4K回放批次。")
    scale=height/1080
    if any(b - a not in {16, 17} for a, b in zip(starts, starts[1:])):
        raise ValueError("回放不是连续60Hz采样。")
    state_path = directory / "lyric-state.csv"
    if not state_path.exists():
        raise ValueError("缺少生产逐帧行身份/透明度，不能区分正常淡出和倒退。")
    states = {}
    for state in csv.DictReader(state_path.open(encoding="utf-8")):
        states.setdefault((int(state["frame"]), int(state["lane"])), []).append((int(state["line"]), float(state["opacity"])))
    previous, counts, regressions, fades = [None, None], [], [], []
    for index, path in enumerate(images):
        pixels = np.asarray(Image.open(path).convert("RGB"), dtype=np.int16)
        if pixels.shape != (height, height*16//9, 3):
            raise ValueError("动画画布尺寸不一致。")
        frame_counts = []
        # 1080p本轮实际布局：下行Ruby约在823px，必须划入下轨，避免误报为上轨倒退。
        for lane, (top, bottom) in enumerate([(610, 805), (805, 1010)]):
            top,bottom=round(top*scale),round(bottom*scale)
            area = pixels[top:bottom]
            mask = (area[:, :, 1] - area[:, :, 0] > 80) & (area[:, :, 2] - area[:, :, 0] > 60)
            if previous[lane] is not None:
                lost = int(np.count_nonzero(previous[lane] & ~mask))
                if lost > 3*scale*scale:
                    before, after = dict(states.get((index-1, lane), [])), dict(states.get((index, lane), []))
                    changed = set(before) != set(after) or any(after[key] < value - .000001 for key, value in before.items() if key in after)
                    event = {"frame": index, "time_ms": starts[index], "lane": lane, "lost_colored_pixels": lost}
                    (fades if changed else regressions).append(event)
            previous[lane] = mask
            frame_counts.append(int(mask.sum()))
        counts.append({"frame": index, "time_ms": starts[index], "upper_colored_pixels": frame_counts[0], "lower_colored_pixels": frame_counts[1]})
    target = directory / "preview.mp4"
    command = ["ffmpeg", "-v", "error", "-y", "-framerate", "60", "-i", str(directory / "frame-%06d.png"),
               "-ss", str(starts[0] / 1000), "-i", str(audio), "-t", str(len(images) / 60), "-map", "0:v:0", "-map", "1:a:0",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", str(target)]
    subprocess.run(command, check=True)
    # 独立完整解码，不能只看封装元数据就报告视频成功。
    decoded = subprocess.run(["ffmpeg", "-v", "error", "-i", str(target), "-map", "0:v:0", "-f", "null", "-"], capture_output=True, check=True)
    if decoded.stderr:
        raise ValueError("编码后视频解码存在诊断错误。")
    probe = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames", "-show_entries", "stream=nb_read_frames,r_frame_rate,width,height", "-of", "json", str(target)], capture_output=True, text=True, check=True).stdout)["streams"][0]
    if int(probe["nb_read_frames"]) != len(images) or probe["r_frame_rate"] != "60/1":
        raise ValueError("编码后连续视频掉帧或帧率错误。")
    result = {"status": "连续60Hz生产帧与完整视频解码检查通过", "frames": len(images), "start_ms": starts[0], "end_ms": starts[-1],
              "pixel_regressions": regressions, "pixel_monotonic": not regressions, "video_sha256": digest(target), "audio_sha256": digest(audio),
              "expected_fade_events": fades,
              "audio_listening": "未人工听验", "limitation": "像素单调性不等于自然或声学准确；全库速度和行间顺序由C++曲线审计独立检验", "counts": counts}
    save(directory / "animation-validation.json", result)
    print(f"连续动画：{len(images)}帧完整解码；像素倒退{len(regressions)}处，声音仍待听验。")
    return result


def main() -> int:
    """指定连续生产帧目录与对应原音频，视频及逐帧审计输出在原目录。"""
    sys.stdout.reconfigure(encoding="utf-8")
    parser = ChineseParser(description="核验连续动画并生成原声MP4。", add_help=False, usage="%(prog)s [选项]")
    parser._optionals.title = "选项"
    parser.add_argument("-h", "--help", action="help", help="显示帮助")
    # 帧目录参数：输入必须由真实生产DX11回放的--animation生成。
    parser.add_argument("--frames-dir", type=Path, required=True, help="连续PNG与frames.csv目录；也是输出结果目录")
    # 音频参数：使用同一首原时钟音频，不能使用重新变速的片段。
    parser.add_argument("--audio", type=Path, required=True, help="与歌词同钟的完整本地音频")
    args = parser.parse_args()
    verify(args.frames_dir, args.audio)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
