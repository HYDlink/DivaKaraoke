#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""对既有审计中缺少原生人声的十首曲比较混合输入和Hybrid Demucs分离输入。"""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import wave

from align_singing_benchmark import ChineseParser, align_case, digest, load_reviewed_core, prepare_model, read_wave, save
from run_audio_plan_b import ROOT, cut_wave, log, prepare_song, write_coverage


def decode_mix(track: dict, directory: Path) -> tuple[Path, Path]:
    """保留原OGG，解码可听声道的立体声混合和16k对齐输入，记录实际布局。"""
    audio = Path(track["audio"])
    if digest(audio).lower() != track["audio_sha256"].lower():
        raise ValueError("原始音频与审计哈希不同。")
    probe = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=channels", "-of", "json", str(audio)], capture_output=True, check=True).stdout)
    count = probe["streams"][0]["channels"]
    audible = [i for i in range(count) if i // 2 not in (1, 3)] or list(range(count))
    left = [i for i in audible if i % 2 == 0] or audible
    right = [i for i in audible if i % 2 == 1] or left
    expression = "pan=stereo|c0=" + "+".join(f"{1/len(left):.9f}*c{i}" for i in left)
    expression += "|c1=" + "+".join(f"{1/len(right):.9f}*c{i}" for i in right)
    directory.mkdir(parents=True, exist_ok=True)
    stereo, mono = directory / "mix-stereo-44100.wav", directory / "mix-mono-16000.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(audio), "-af", expression, "-ar", "44100", "-c:a", "pcm_s16le", str(stereo)], capture_output=True, check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(stereo), "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(mono)], capture_output=True, check=True)
    save(directory / "source.json", {"audio": str(audio), "sha256": digest(audio), "category": track["category"],
                                     "original_channels": count, "mixed_channels": audible, "kind": "原始混合内容，不宣称纯人声"})
    return stereo, mono


def separate(stereo: Path, target: Path, separator, model) -> dict:
    """调用Yohane原有Hybrid Demucs分段推理，保存估计人声，不修改第三方算法。"""
    import numpy as np
    import torch
    import torchaudio
    with wave.open(str(stereo), "rb") as stream:
        if stream.getnchannels() != 2 or stream.getframerate() != 44100:
            raise ValueError("分离器输入必须保留44.1k立体声。")
        raw = np.frombuffer(stream.readframes(stream.getnframes()), dtype="<i2").astype(np.float32).reshape(-1, 2).T.copy() / 32768
    waveform = torch.from_numpy(raw).to(separator.device)
    reference = waveform.mean(0)
    deviation = reference.std()
    if deviation.item() < 1e-6:
        raise ValueError("混合输入近乎静音，未强行分离。")
    mean = reference.mean()
    torch.cuda.synchronize()
    started = time.perf_counter()
    sources = separator.separate_sources(((waveform - mean) / deviation)[None], 44100, model)[0]
    vocals = sources[list(model.sources).index("vocals")] * deviation + mean
    vocals = torchaudio.functional.resample(vocals.mean(0, keepdim=True), 44100, 16000).squeeze(0).detach().cpu()
    torch.cuda.synchronize()
    seconds = time.perf_counter() - started
    if not torch.isfinite(vocals).all() or vocals.square().mean().sqrt().item() < 1e-6:
        raise ValueError("分离输出无效或近乎静音。")
    pcm = (vocals.clamp(-1, 1).numpy() * 32767).round().astype("<i2")
    with wave.open(str(target), "wb") as stream:
        stream.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        stream.writeframes(pcm.tobytes())
    result = {"kind": "Hybrid Demucs估计人声，不是原生分轨", "input_sha256": digest(stereo), "output_sha256": digest(target),
              "seconds": seconds, "samples": len(pcm), "sources": list(model.sources)}
    save(target.with_suffix(".json"), result)
    del sources, waveform
    torch.cuda.empty_cache()
    return result


def evaluate(root: Path, cache: Path, entry: dict, track: dict, target: Path, mode: str, engine, modules) -> dict:
    """每行运行两种留边；首个完整读音行增加静音/错词对照，完整保存所有结果。"""
    import torch
    pv = int(entry["pv_id"])
    directory = root / "songs" / f"PV{pv:03d}"
    manifest = prepare_song(cache, entry, track, directory, mode, target)
    song = {"pv_id": pv, "title": track["title"], "lines": manifest["line_count"], "candidate_lines": 0,
            "candidate_rows": [], "sensitive_rows": [], "status": "混合输入候选待听验" if mode == "mixed" else "分离人声候选待听验", "input_mode": mode}
    scores = []
    for index, item in enumerate(manifest["items"]):
        number = item["runtime_line"]
        results = directory / "results"
        try:
            clip = Path(item["candidates"][0]["file"])
            waveform = read_wave(clip)
            a = align_case(engine, modules, item, waveform, item["romaji"], "vocal", item["alignment_offset_ms"], results)
            b = align_case(engine, modules, item, waveform[:, 4000:-4000], item["romaji"], "vocal_trim250", item["alignment_offset_ms"] + 250, results)
            if not a.get("kana_units") or len(a["tokens"]) != len(b["tokens"]):
                raise ValueError("假名消费或双留边对照不完整。")
            for value, label in [(a, "vocal"), (b, "vocal_trim250")]:
                value["audio_input_mode"] = mode
                value["source_audio_sha256"] = digest(target)
                save(results / f"row{number:02d}-{label}.json", value)
            change = max(abs(x[k] - y[k]) for x, y in zip(a["tokens"], b["tokens"]) for k in ("start_ms", "end_ms"))
            if change > 100:
                song["sensitive_rows"].append(number)
            song["candidate_lines"] += 1
            song["candidate_rows"].append(number)
            scores.append(a["mean_token_score"])
            if index == 0:
                align_case(engine, modules, item, torch.zeros_like(waveform), item["romaji"], "silence", item["alignment_offset_ms"], results)
                wrong = item["romaji"].translate(str.maketrans("aiueo", "iueoa"))
                align_case(engine, modules, item, waveform, wrong, "wrong_lyrics", item["alignment_offset_ms"], results)
            log(root, f"PV{pv:03d}第{number}/{song['lines']}句完成；裁剪差{change:.1f}ms，仅为候选。")
        except Exception as error:
            save(results / f"row{number:02d}-failure.json", {"状态": "该行失败", "原因": str(error), "类型": type(error).__name__})
            log(root, f"PV{pv:03d}第{number}句失败，已保存原始诊断。")
            torch.cuda.empty_cache()
    song["mean_target_token_score"] = sum(scores) / len(scores) if scores else None
    song["reading_unresolved"] = manifest["unresolved_rows"]
    save(directory / "evaluation.json", song)
    return song


def run(args) -> None:
    """自动定位十首并分两阶段全部实跑，日志与两条路线保持隔离。"""
    import torch
    if not torch.cuda.is_available():
        raise ValueError("CUDA不可用，没有静默退回CPU。")
    root = args.output_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    save(root / "run.lock", {"pid": os.getpid(), "device": "cuda", "started": time.time()})
    torch.set_num_threads(4)
    cache = ROOT / "artifacts/v3-iteration-3/export/cache"
    tracks = json.loads((ROOT / "artifacts/non-vocal-library-audit/library-audit.json").read_text(encoding="utf-8"))["tracks"]
    tracks = [t for t in tracks if t.get("in_lyric_cache") and t["variant"] == "默认" and t["category"] != "active_split_candidate"]
    tracks.sort(key=lambda t: (t["pv_id"] != 261, t["pv_id"]))
    entries = {int(e["pv_id"]): e for e in json.loads((cache / "export-manifest.json").read_text(encoding="utf-8"))["entries"]}
    save(root / "cohort.json", {"tracks": tracks, "count": len(tracks), "selection": "既有歌词默认曲审计非active_split_candidate，不猜ID"})
    model_path, model_lock = prepare_model(ROOT / "artifacts/audio-character-timing/models", False)
    modules = load_reviewed_core(ROOT / "artifacts/audio-character-timing/yohane")
    engine = modules[0].Wav2Vec2ForcedAligner(str(model_path))
    engine.model.eval()
    decoded = {}
    try:
        for mode in ("mixed", "separated"):
            variant = root / ("direct" if mode == "mixed" else "separated")
            variant.mkdir(parents=True, exist_ok=True)
            songs = []
            separator = sep_model = None
            if mode == "separated":
                log(root, "正在加载官方Hybrid Demucs分离器；原始混合输入对照已完成。")
                torch.hub.set_dir(str(root / "separation-models"))
                separator = modules[0].HybridDemucsSeparator(segment=10, overlap=.1)
                sep_model = separator.bundle.get_model().to(separator.device)
                weights = list((root / "separation-models").rglob("*.pt"))
                save(root / "separation-model.json", {"model": "HDEMUCS_HIGH_MUSDB_PLUS", "weights": {str(p.resolve()): digest(p) for p in weights}, "torch": torch.__version__, "algorithm_changes": False})
            for track in tracks:
                pv = int(track["pv_id"])
                log(root, f"开始PV{pv:03d} {track['title']}，路线：" + ("混合原轨" if mode == "mixed" else "模型分离人声"))
                try:
                    if pv not in decoded:
                        decoded[pv] = decode_mix(track, root / "sources" / f"PV{pv:03d}")
                    stereo, mono = decoded[pv]
                    target = mono
                    if mode == "separated":
                        target = root / "sources" / f"PV{pv:03d}" / "estimated-vocals-16000.wav"
                        detail = separate(stereo, target, separator, sep_model)
                        log(root, f"PV{pv:03d}人声估计已生成，用时{detail['seconds']:.1f}秒。")
                    record = evaluate(variant, cache, entries[pv], track, target, mode, engine, modules)
                except Exception as error:
                    record = {"pv_id": pv, "title": track["title"], "lines": entries[pv]["timing"]["lines"], "candidate_lines": 0,
                              "status": "该路线未完成", "reason": str(error), "error_type": type(error).__name__}
                    log(root, f"PV{pv:03d}该路线失败，保留诊断继续其它曲。")
                songs.append(record)
                write_coverage(variant, songs, len(tracks), True)
            write_coverage(variant, songs, len(tracks), False)
            if sep_model is not None:
                del sep_model
                torch.cuda.empty_cache()
        save(root / "finished.json", {"status": "十首双路线实际实验结束", "alignment_model": model_lock["revision"], "production_files_changed": False})
        log(root, "十首混合/分离路线均已结束；结果尚未自动安装。")
    finally:
        (root / "run.lock").unlink(missing_ok=True)


def main() -> int:
    """提供十首补扫入口，所有推理本地运行，不调用LLM。"""
    sys.stdout.reconfigure(encoding="utf-8")
    parser = ChineseParser(description="补扫没有原生人声的十首曲。", add_help=False, usage="%(prog)s [选项]")
    parser._optionals.title = "选项"
    parser.add_argument("-h", "--help", action="help", help="显示帮助")
    # 输出目录参数：分开保存原轨、混合与分离时间、模型权重指纹和进度，不写游戏。
    parser.add_argument("--output-dir", type=Path, default=ROOT / "artifacts/audio-plan-b-mixed-20261026", help="十首补扫实验目录")
    args = parser.parse_args()
    if not args.output_dir.resolve().is_relative_to(ROOT / "artifacts"):
        raise ValueError("实验输出必须位于项目artifacts目录。")
    run(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
