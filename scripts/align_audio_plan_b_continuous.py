#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用整曲已知歌词连续CTC对齐，验证逐句裁剪串入前后句的问题。"""
import json
import os
from pathlib import Path
import shutil
import sys
import time

from align_singing_benchmark import ChineseParser, digest, load_reviewed_core, prepare_model, read_wave, save
from run_audio_plan_b import ROOT, log
from audit_audio_clock import audio_clock


def align_song(engine, modules, manifest: dict, readings: list[dict], waveform, label: str, offset: int, output: Path, save_emission: bool = False) -> dict:
    """所有行一次消费完整已知读音，再按原行词数分回，不允许相邻句倒序交叠。"""
    import torch
    lyrics = modules[1].Lyrics("\n".join(r["romaji"] for r in readings))
    if len(lyrics.lines) != len(readings) or any(not line.transcript for line in lyrics.lines):
        raise ValueError("存在空的已知读音行，未删除该行后强配。")
    tokens = engine.tokenize(lyrics.transcript)
    if any(engine.tokenizer.unk_token_id in word for word in tokens):
        raise ValueError("整曲已知文本包含未知token。")
    torch.cuda.synchronize()
    torch.cuda.reset_peak_memory_stats()
    started = time.perf_counter()
    emission, words = engine.align(tokens, waveform, 16000)
    # 原始帧保存参数：短上下文复核需要留存可独立重验的声学概率，不修改第三方模型。
    if save_emission:
        import numpy as np
        output.mkdir(parents=True,exist_ok=True)
        np.savez_compressed(output/(label+".emission.npz"),log_probabilities=emission.detach().cpu().numpy())
    torch.cuda.synchronize()
    seconds = time.perf_counter() - started
    ratio = waveform.shape[1] / 16 / emission.shape[1]
    items = {r["runtime_line"]: r for r in manifest["items"]}
    cursor = 0
    records = []
    for number, (line, reading) in enumerate(zip(lyrics.lines, readings), 1):
        number=reading.get("runtime_index",number)
        word_count = len(line.transcript)
        spans = [s for word in words[cursor:cursor + word_count] for s in word]
        cursor += word_count
        labels = [engine.tokenizer.convert_ids_to_tokens(s.token) for s in spans]
        if labels != list("".join(line.transcript)):
            raise ValueError("整曲token未完整对应某行已知文本。")
        token_rows = [{"token_id": s.token, "token": ch, "start_frame": s.start, "end_frame": s.end,
                       "score": float(s.score), "start_ms": offset + s.start * ratio, "end_ms": offset + s.end * ratio} for s, ch in zip(spans, labels)]
        result = {"runtime_line": number, "text": reading["japanese"], "romaji": reading["romaji"], "case": label,
                  "context": "whole_song", "crop_start_ms": offset, "tokens": token_rows, "status": "连续整曲原始候选，精度未验收",
                  "production_eligible": False, "acoustic_error_ms": None, "nominal_frame_stride_ms": 20,
                  "yohane_ratio_ms": ratio, "model_audio_seconds": waveform.shape[1] / 16000}
        result["timestamp_clock"] = "pv"
        result["audio_to_pv_ms"] = manifest["audio_clock"]["offset_ms"]
        result["mean_token_score"] = sum(t["score"] for t in token_rows)/len(token_rows)
        item = items.get(number)
        if item and "".join(u["roman"] for u in item["reading_units"]) == "".join(line.transcript):
            units, position = [], 0
            for unit in item["reading_units"]:
                length = len(unit["roman"])
                units.append({**unit, "start_ms": token_rows[position]["start_ms"], "end_ms": token_rows[position + length - 1]["end_ms"]})
                position += length
            result["kana_units"] = units
        save(output / "results" / f"row{number:02d}-{label}.json", result)
        records.append({"line": number, "start_ms": token_rows[0]["start_ms"], "end_ms": token_rows[-1]["end_ms"], "mapped": bool(result.get("kana_units"))})
    if any(a["end_ms"] > b["start_ms"] for a, b in zip(records, records[1:])):
        raise ValueError("整曲分行后出现不可能的相邻词序重叠。")
    return {"label": label, "seconds": seconds, "peak_gpu_mib": torch.cuda.max_memory_allocated() / 1048576, "rows": records}


def run(args) -> None:
    """在独立输出目录测试Dear和PV809，保留旧逐句结果便于逐项对比。"""
    import torch
    if not torch.cuda.is_available():
        raise ValueError("CUDA不可用。")
    root = args.output_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(4)
    path, locked = prepare_model(ROOT / "artifacts/audio-character-timing/models", False)
    modules = load_reviewed_core(ROOT / "artifacts/audio-character-timing/yohane")
    engine = modules[0].Wav2Vec2ForcedAligner(str(path))
    engine.model.eval()
    cache = ROOT / "artifacts/v3-iteration-3/export/cache"
    for pv in [int(v) for v in args.pv_ids.split(",")]:
        target = root / "songs" / f"PV{pv:03d}"
        target.mkdir(parents=True, exist_ok=True)
        try:
            source = args.audio_dir / "songs" / f"PV{pv:03d}"
            manifest = json.loads((source / "input-manifest.json").read_text(encoding="utf-8"))
            audit = json.loads((cache / f"PV{pv:03d}.ruby.audit.json").read_text(encoding="utf-8"))
            readings = sorted([r for r in audit["rows"] if r.get("runtime_index")], key=lambda r: r["runtime_index"])
            items = {r["runtime_line"]:r for r in manifest["items"]}
            for reading in readings:
                item=items.get(reading["runtime_index"])
                if item and item.get("source_romaji")==reading["romaji"]:
                    reading["source_romaji"]=reading["romaji"]
                    reading["romaji"]=item["romaji"]
            if len(readings) != manifest["line_count"] or any(not r.get("romaji") for r in readings):
                raise ValueError("整曲有缺失已知读音，未丢弃歌词强配。")
            clock = audio_clock(json.loads((cache / f"PV{pv:03d}.json").read_text(encoding="utf-8")))
            if clock["offset_ms"] is None:
                raise ValueError("音乐起点存在歧义，整曲路径不能猜PV时钟。")
            manifest["audio_clock"] = clock
            waveform = read_wave(source / "vocal.wav")
            details = []
            for label, value, offset in [("vocal", waveform, 0), ("vocal_trim250", waveform[:,4000:-4000], 250)]:
                log(root, f"PV{pv:03d}开始整曲连续对齐：{len(readings)}行，输入{value.shape[1]/16000:.1f}秒。")
                details.append(align_song(engine, modules, manifest, readings, value, label, offset + clock["offset_ms"], target))
                log(root, f"PV{pv:03d}整曲路径完成，用时{details[-1]['seconds']:.2f}秒。")
            save(target / "input-manifest.json", manifest)
            save(target / "continuous-audit.json", {"model": locked["revision"], "source_audio_sha256": digest(source / "vocal.wav"),
                                                    "runner_sha256": digest(Path(__file__)), "details": details, "acoustic_accuracy": "未验收"})
        except Exception as error:
            save(target / "failure.json", {"状态": "整曲实验失败", "原因": str(error), "类型": type(error).__name__})
            log(root, f"PV{pv:03d}整曲实验失败，保留原逐句结果。")
            torch.cuda.empty_cache()


def main() -> int:
    """指定复核曲号和独立目录，不写当前安装时间文件。"""
    sys.stdout.reconfigure(encoding="utf-8")
    parser = ChineseParser(description="整曲连续音频对齐诊断。", add_help=False, usage="%(prog)s [选项]")
    parser._optionals.title = "选项"
    parser.add_argument("-h", "--help", action="help", help="显示帮助")
    # 曲号参数：优先用户六图涉及的Dear与愛の詩。
    parser.add_argument("--pv-ids", default="45,809", help="逗号分隔曲号")
    # 声学输入目录参数：可使用本轮明确假名规范化清单，默认兼容历史B结果。
    parser.add_argument("--audio-dir",type=Path,default=ROOT/"artifacts/audio-plan-b",help="本轮输入清单与全曲音频目录")
    # 输出目录参数：独立保存整曲路径，禁止覆盖旧逐句音频证据。
    parser.add_argument("--output-dir", type=Path, default=ROOT / "artifacts/audio-plan-b-context-20261026", help="连续对齐实验目录")
    args = parser.parse_args()
    if not args.output_dir.resolve().is_relative_to(ROOT / "artifacts"):
        raise ValueError("输出必须在项目artifacts内。")
    run(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
