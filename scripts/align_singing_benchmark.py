#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""隔离运行Yohane声学对齐基准，保存原始证据与负例，不生成正式Mod时间文件。"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import importlib.metadata
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import types
import wave


class ChineseParser(argparse.ArgumentParser):
    """以中文说明参数错误，技术参数名称仍保持可复制。"""

    def error(self, message: str) -> None:
        """避免把默认英文参数错误直接作为控制台提示。"""
        self.exit(2, "参数错误：请用--help检查所需路径和下载选项。\n")

    def format_help(self) -> str:
        """将帮助中的默认用法标题转为中文。"""
        return super().format_help().replace("usage:", "用法：", 1)

    def format_usage(self) -> str:
        """将单独输出的参数用法标题转为中文。"""
        return super().format_usage().replace("usage:", "用法：", 1)


def digest(path: Path) -> str:
    """分块计算具体输入文件指纹，避免混用不同模型或歌词版本。"""
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1048576), b""):
            result.update(block)
    return result.hexdigest()


def save(path: Path, value: dict) -> None:
    """以UTF-8保存实验结果文件，保留原始输出和未验证标记。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def prepare_model(directory: Path, allow_download: bool) -> tuple[Path, dict]:
    """仅在显式授权下载时获取官方模型，冻结提交并记录每个本地模型文件指纹。"""
    record = directory / "model-lock.json"
    if record.exists():
        locked = json.loads(record.read_text(encoding="utf-8"))
        model = Path(locked["snapshot"])
        if any(digest(model / name) != value for name, value in locked["files"].items()):
            raise ValueError("模型缓存指纹变化，拒绝继续实验。")
        return model, locked
    if not allow_download:
        raise ValueError("尚无锁定模型，请显式使用--download-model首次下载。")
    from huggingface_hub import HfApi, snapshot_download
    model_id = "NextFire/mms-300m-ForcedAligner-karaoke-ja-Latn"
    info = HfApi().model_info(model_id)
    print("正在下载日语卡拉OK声学模型，冻结其具体提交；音频不会上传。", flush=True)
    model = Path(snapshot_download(model_id, revision=info.sha, cache_dir=directory / "hub",
                                  allow_patterns=["*.json", "*.safetensors", "README.md", "LICENSE*"], max_workers=2))
    if not (model / "model.safetensors").is_file():
        raise ValueError("未得到预期安全权重，拒绝改用未知格式。")
    locked = {"model_id": model_id, "revision": info.sha, "snapshot": str(model.resolve()),
              "files": {str(p.relative_to(model)): digest(p) for p in model.rglob("*") if p.is_file()},
              "license": "CC-BY-NC-SA-4.0；模型不随Mod分发"}
    save(record, locked)
    return model, locked


def load_reviewed_core(source: Path):
    """只导入已审查的Yohane核心模块，绕过需要TorchCodec的文件解码入口，不改上游算法。"""
    package = types.ModuleType("yohane")
    package.__path__ = [str(source / "yohane")]
    sys.modules["yohane"] = package
    return tuple(importlib.import_module("yohane." + name) for name in ("audio", "lyrics", "subtitles"))


def read_wave(path: Path):
    """读取已准备的16k单声道PCM16，禁止把四声道混合后当人声。"""
    import numpy as np
    import torch
    with wave.open(str(path), "rb") as stream:
        if stream.getframerate() != 16000 or stream.getnchannels() != 1 or stream.getsampwidth() != 2:
            raise ValueError("基准音频不是16k单声道PCM16。")
        samples = np.frombuffer(stream.readframes(stream.getnframes()), dtype="<i2").astype(np.float32) / 32768
    return torch.from_numpy(samples.copy()).unsqueeze(0)


def align_case(engine, modules, item: dict, waveform, romaji: str, label: str, offset_ms: float, output: Path) -> dict:
    """保存声学token与音节原始边界，负例也保留结果而不冒称成功。"""
    import numpy as np
    import torch
    audio, lyrics_module, subtitles = modules
    lyrics = lyrics_module.Lyrics(romaji)
    tokens = engine.tokenize(lyrics.transcript)
    if any(engine.tokenizer.unk_token_id in sequence for sequence in tokens):
        raise ValueError("已知歌词含模型未知token，不能强行省略。")
    if engine.device.type == "cuda":
        torch.cuda.synchronize()
        torch.cuda.reset_peak_memory_stats()
    started = time.perf_counter()
    emission, spans = engine.align(tokens, waveform, 16000)
    if engine.device.type == "cuda":
        torch.cuda.synchronize()
    elapsed = time.perf_counter() - started
    timed = subtitles.time_lyrics(lyrics, waveform, 16000, engine.tokenize, emission, spans)
    flattened = [span for word in spans for span in word]
    frames = emission.shape[1]
    ratio_ms = waveform.shape[1] / 16 / frames
    nominal_ms = float(np.prod(engine.model.config.conv_stride)) / 16
    token_rows = [{"token_id": span.token, "token": engine.tokenizer.convert_ids_to_tokens(span.token),
                   "start_frame": span.start, "end_frame": span.end,
                   "score": float(span.score), "start_ms": offset_ms + span.start * ratio_ms,
                   "end_ms": offset_ms + span.end * ratio_ms} for span in flattened]
    syllables = [{"roman": syl.value, "start_ms": offset_ms + syl.start_s * 1000,
                  "end_ms": offset_ms + syl.end_s * 1000} for line in timed for syl in line if syl is not None]
    if len(flattened) != sum(map(len, tokens)) or any(s["end_frame"] <= s["start_frame"] for s in token_rows):
        raise ValueError("原声学token未完整消费或产生空时段。")
    if any(a["end_frame"] > b["start_frame"] for a, b in zip(token_rows, token_rows[1:])):
        raise ValueError("声学token产生非单调路径。")
    # 同时记录Yohane长度比换算和模型名义步长，不把约20ms帧格点说成准确率。
    result = {"case": label, "runtime_line": item["runtime_line"], "text": item["text"], "romaji": romaji,
              "status": "原始强制路径已生成，质量未验收", "crop_start_ms": offset_ms,
              "samples": waveform.shape[1], "frames": frames, "yohane_ratio_ms": ratio_ms,
              "nominal_frame_stride_ms": nominal_ms, "inference_seconds": elapsed,
              "audio_seconds": waveform.shape[1] / 16000, "tokens": token_rows, "syllables": syllables,
              "mean_token_score": float(np.mean([s["score"] for s in token_rows])),
              "acoustic_error_ms": None, "production_eligible": False}
    # 原始帧仍属于裁剪音频，导出毫秒属于PV；明确保存两者换算，避免二次加偏移。
    result["timestamp_clock"] = "pv"
    result["audio_to_pv_ms"] = item.get("audio_to_pv_ms", 0)
    result["audio_crop_start_ms"] = offset_ms - result["audio_to_pv_ms"]
    if engine.device.type == "cuda":
        result["gpu_peak_allocated_bytes"] = torch.cuda.max_memory_allocated()
    # 假名单元按自身实际罗马字token消费范围映射，不按字符数或整句时间均分。
    reading_units = item.get("reading_units", item.get("mouth_units", []))
    unit_text = "".join(u["roman"] for u in reading_units)
    target_text = "".join(lyrics.transcript)
    token_letters = [engine.tokenizer.convert_ids_to_tokens(span.token) for span in flattened]
    if label.startswith("vocal") and unit_text == target_text and token_letters == list(target_text):
        units, position = [], 0
        for unit in reading_units:
            length = len(unit["roman"])
            if length == 0:
                raise ValueError("正常假名单元没有可消费的声学token。")
            units.append({"kana": unit["kana"], "roman": unit["roman"], "source_start": unit["source_start"],
                          "source_end": unit["source_end"], "start_ms": token_rows[position]["start_ms"],
                          "end_ms": token_rows[position + length - 1]["end_ms"],
                          "mouth_start_ms": unit.get("start_ms"), "mouth_end_ms": unit.get("end_ms")})
            position += length
        result["kana_units"] = units
    else:
        result["kana_mapping"] = "负例或罗马字token消费关系未证明，未生成假名时间"
    output.mkdir(parents=True, exist_ok=True)
    name = f"row{item['runtime_line']:02d}-{label}"
    np.savez_compressed(output / (name + ".npz"), log_probabilities=emission.detach().cpu().numpy())
    save(output / (name + ".json"), result)
    labels = {"vocal": "人声", "vocal_trim250": "缩短留边人声", "accompaniment": "伴奏", "silence": "静音", "wrong_lyrics": "错误歌词"}
    print(f"已运行第{item['runtime_line']}行的{labels[label]}对照，耗时{elapsed:.2f}秒；边界准确率仍待验收。", flush=True)
    return result


def run(args) -> dict:
    """冻结输入与环境，实际执行人声、留边变化及伴奏/静音/错词负例。"""
    import torch
    dependency_paths = [Path(__file__), args.input_manifest] + [args.source_dir / "yohane" / (name + ".py") for name in ("audio", "lyrics", "subtitles")]
    dependency_hashes = {str(path.resolve()): digest(path) for path in dependency_paths}
    torch.set_num_threads(4)
    if args.device == "cuda" and not torch.cuda.is_available():
        raise ValueError("明确要求GPU，但当前环境无法使用CUDA，拒绝静默退回CPU。")
    model, model_lock = prepare_model(args.model_dir.resolve(), args.download_model)
    modules = load_reviewed_core(args.source_dir.resolve())
    engine = modules[0].Wav2Vec2ForcedAligner(str(model))
    if args.device != "auto" and str(engine.device) != args.device:
        engine.device = torch.device(args.device)
        engine.model.to(engine.device)
    engine.model.eval()
    manifest_hash = digest(args.input_manifest)
    manifest = json.loads(args.input_manifest.read_text(encoding="utf-8"))
    rows = []
    for item in manifest["items"]:
        for first, label in ((2, "vocal"), (0, "accompaniment")):
            candidate = next(c for c in item["candidates"] if c["channels_zero_based"][0] == first)
            path = Path(candidate["file"])
            if digest(path) != candidate["sha256"]:
                raise ValueError("声道片段哈希变化，拒绝生成混合版本结果。")
            waveform = read_wave(path)
            rows.append(align_case(engine, modules, item, waveform, item["romaji"], label, item["crop_start_ms"], args.output_dir))
            if first == 2:
                rows.append(align_case(engine, modules, item, waveform[:, 4000:-4000], item["romaji"], "vocal_trim250", item["crop_start_ms"] + 250, args.output_dir))
                if item["runtime_line"] == 1:
                    rows.append(align_case(engine, modules, item, torch.zeros_like(waveform), item["romaji"], "silence", item["crop_start_ms"], args.output_dir))
                    wrong = item["romaji"].translate(str.maketrans("aiueo", "iueoa"))
                    rows.append(align_case(engine, modules, item, waveform, wrong, "wrong_lyrics", item["crop_start_ms"], args.output_dir))
    if any(digest(Path(path)) != value for path, value in dependency_hashes.items()):
        raise ValueError("对齐期间输入或算法变化，拒绝保存混合版本总清单。")
    revision = subprocess.run(["git", "-C", str(args.source_dir), "rev-parse", "HEAD"], capture_output=True, check=True).stdout.decode().strip()
    result = {"status": "真实模型实验完成，声学精度/生产资格未验收", "input_manifest_sha256": manifest_hash,
              "model": model_lock, "yohane_revision": revision, "runner_sha256": digest(Path(__file__)),
              "core_files": {name: digest(args.source_dir / "yohane" / (name + ".py")) for name in ("audio", "lyrics", "subtitles")},
              "device": str(engine.device), "threads": torch.get_num_threads(),
              "gpu_name": torch.cuda.get_device_name() if engine.device.type == "cuda" else None,
              "gpu_peak_allocated_bytes": max((r.get("gpu_peak_allocated_bytes", 0) for r in rows), default=0),
              "dependencies": dependency_hashes,
              "versions": {name: importlib.metadata.version(name) for name in ("torch", "torchaudio", "transformers", "huggingface-hub")},
              "cases": [{k: r[k] for k in ("case", "runtime_line", "mean_token_score", "inference_seconds", "audio_seconds")} for r in rows],
              "production_files_changed": False, "acoustic_error_ms": None}
    save(args.output_dir / "experiment.json", result)
    return result


def main() -> int:
    """接收明确的实验路径和下载选项，以中文报告实际执行状态。"""
    sys.stdout.reconfigure(encoding="utf-8")
    parser = ChineseParser(description="运行隔离人声强制对齐基准。", add_help=False, usage="%(prog)s [选项]")
    parser._optionals.title = "选项"
    parser.add_argument("-h", "--help", action="help", help="显示帮助")
    # 输入清单参数：必须由现有准备脚本生成并绑定音频片段哈希。
    parser.add_argument("--input-manifest", type=Path, required=True, help="准备好的基准输入JSON")
    # 源码参数：已审查且冻结提交的官方Yohane仓库目录。
    parser.add_argument("--source-dir", type=Path, required=True, help="本地官方Yohane源码目录")
    # 模型目录参数：独立缓存模型快照和版本锁，不访问用户默认缓存。
    parser.add_argument("--model-dir", type=Path, required=True, help="隔离模型缓存目录")
    # 输出结果文件目录参数：保存原token、音节、假名候选及负例的JSON和后验NPZ。
    parser.add_argument("--output-dir", type=Path, required=True, help="实验结果目录，不得指定正式歌词目录")
    # 下载参数：首次运行显式允许从官方模型页下载权重，不上传音频。
    parser.add_argument("--download-model", action="store_true", help="首次下载并冻结日语卡拉OK模型")
    # 设备参数：明确要求CUDA时不可因依赖问题静默退回CPU。
    parser.add_argument("--device", choices=["auto", "cpu", "cuda"], default="auto", help="选择自动、CPU或CUDA设备")
    args = parser.parse_args()
    artifacts = Path(__file__).resolve().parents[1] / "artifacts"
    if any(not path.resolve().is_relative_to(artifacts) for path in (args.output_dir, args.model_dir)):
        print("实验输出和模型缓存必须位于项目artifacts目录，拒绝写入正式歌词或用户默认缓存。")
        return 2
    args.output_dir.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("HF_HOME", str(args.model_dir.resolve()))
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
    os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
    try:
        run(args)
    except Exception as error:
        save(args.output_dir / "failure.json", {"状态": "实验未完成", "异常类型": type(error).__name__, "原始诊断": str(error)})
        print(f"声学基准未完成：{type(error).__name__}，原始诊断已保存failure.json。", flush=True)
        return 1
    print("声学基准已完成；正式覆盖、游戏时间文件和DLL未修改。", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
