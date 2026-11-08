#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把Dear方案B两种裁剪边界渲染成可听验MP4，不修改游戏或声学数据。"""
import json
from pathlib import Path
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont
from align_singing_benchmark import ChineseParser


def progress(unit: dict, timestamp: float) -> float:
    """在单个模型音节时段内求填唱比例，保持单元间真实空隙。"""
    return max(0, min(1, (timestamp - unit["start_ms"]) / (unit["end_ms"] - unit["start_ms"])))


def paint_units(frame, units: list[dict], timestamp: float, y: int, font) -> None:
    """逐假名单元分别裁剪颜色，避免整句均匀渐变。"""
    x = 54
    for unit in units:
        text = unit["kana"]
        width = round(font.getlength(text)) + 8
        base = Image.new("RGB", (width, 75), "#101b2b")
        ImageDraw.Draw(base).text((0, 0), text, font=font, fill="#72859c")
        fill = Image.new("RGB", (width, 75), "#101b2b")
        ImageDraw.Draw(fill).text((0, 0), text, font=font, fill="#40e0c2")
        cut = round((width - 8) * progress(unit, timestamp))
        if cut:
            base.paste(fill.crop((0, 0, cut, 75)), (0, 0))
        frame.paste(base, (x, y))
        x += width


def render(song: Path, output: Path) -> None:
    """离线编码三条重点样本及人声，原时刻直接加裁剪起点，不引入统一偏移。"""
    manifest = json.loads((song / "input-manifest.json").read_text(encoding="utf-8"))
    output.mkdir(parents=True, exist_ok=True)
    # 中文说明与日文歌词分别使用实际覆盖字形的系统字体，避免缺字方框。
    fonts = [ImageFont.truetype(path, size) for path, size in (
        ("C:/Windows/Fonts/msyh.ttc", 34), ("C:/Windows/Fonts/meiryo.ttc", 42),
        ("C:/Windows/Fonts/meiryo.ttc", 38), ("C:/Windows/Fonts/msyh.ttc", 23))]
    for number in (1, 5, 23):
        item = next(r for r in manifest["items"] if r["runtime_line"] == number)
        cases = [json.loads((song / "results" / f"row{number:02d}-{label}.json").read_text(encoding="utf-8")) for label in ("vocal", "vocal_trim250")]
        start, end = item["crop_start_ms"], item["crop_end_ms"]
        target = output / f"Dear-B-row{number:02d}.mp4"
        command = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1280x720", "-r", "25", "-i", "pipe:0",
                   "-ss", str(start / 1000), "-i", str(song / "vocal.wav"), "-t", str((end - start) / 1000), "-c:v", "libx264", "-preset", "fast", "-crf", "20",
                   "-c:a", "aac", "-movflags", "+faststart", "-shortest", str(target)]
        with (output / f"row{number:02d}-encoder.log").open("wb") as error_log:
            process = subprocess.Popen(command, stdin=subprocess.PIPE, stderr=error_log)
            for index in range(round((end - start) / 40)):
                # 音轨裁剪使用OGG时钟，染色求值使用已核实的PV时钟。
                timestamp = start + index * 40 + item.get("audio_to_pv_ms", 0)
                frame = Image.new("RGB", (1280, 720), "#101b2b")
                draw = ImageDraw.Draw(frame)
                draw.text((50, 32), f"Dear / PV045  |  方案B 第{number}句", font=fonts[0], fill="#e8f0fa")
                draw.text((50, 102), item["text"], font=fonts[1], fill="#ffffff")
                draw.text((50, 193), "原始人声对齐 · 留边500ms", font=fonts[3], fill="#afc4d8")
                paint_units(frame, cases[0]["kana_units"], timestamp, 245, fonts[2])
                draw.text((50, 356), "缩短留边对齐 · 留边250ms", font=fonts[3], fill="#afc4d8")
                paint_units(frame, cases[1]["kana_units"], timestamp, 410, fonts[2])
                draw.text((50, 560), f"全曲时刻 {timestamp / 1000:.3f}s | 两组均为独立模型候选，请按听感判断", font=fonts[3], fill="#afc4d8")
                draw.text((50, 620), "没有使用口型修正；裁剪敏感性不是实际误差，尚未发布到游戏", font=fonts[3], fill="#afc4d8")
                if index == 35:
                    frame.save(output / f"row{number:02d}-sample.png")
                process.stdin.write(frame.tobytes())
            process.stdin.close()
            if process.wait() != 0:
                raise ValueError("预览视频编码失败，请读对应编码日志。")
        print(f"已生成Dear第{number}句方案B人声对照视频。", flush=True)


def main() -> int:
    """指定Dear独立缓存和预览输出目录，生成便于用户听验的短视频。"""
    sys.stdout.reconfigure(encoding="utf-8")
    parser = ChineseParser(description="渲染方案B音频候选对照视频。", add_help=False, usage="%(prog)s [选项]")
    parser._optionals.title = "选项"
    parser.add_argument("-h", "--help", action="help", help="显示帮助")
    # 曲目目录参数：包含独立方案B的人声、输入清单和两组原始候选。
    parser.add_argument("--song-dir", type=Path, required=True, help="Dear方案B曲目目录")
    # 输出结果目录参数：保存三段MP4与实际渲染PNG，不写入游戏。
    parser.add_argument("--output-dir", type=Path, required=True, help="预览视频输出目录")
    args = parser.parse_args()
    render(args.song_dir, args.output_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
