#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""对指定行核对原生人声与另一组原始声道，不将整曲非空当逐句有效。"""
import copy
import json
from pathlib import Path
import subprocess
import sys

from align_singing_benchmark import ChineseParser, align_case, digest, load_reviewed_core, prepare_model, read_wave, save
from run_audio_plan_b import ROOT, cut_wave


def run(pv: int, rows: list[int], output: Path) -> None:
    """保持原文与读音单元，逐句比较两组真实声道和两种留边。"""
    import torch
    output.mkdir(parents=True, exist_ok=True)
    source = ROOT / f"artifacts/audio-plan-b/songs/PV{pv:03d}"
    manifest = json.loads((source / "input-manifest.json").read_text(encoding="utf-8"))
    audio = next(Path(p) for p in manifest["inputs"] if p.endswith(".ogg"))
    if digest(audio) != manifest["inputs"][str(audio)]:
        raise ValueError("音源哈希变化，停止诊断。")
    mixed = output / "other-pair.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(audio), "-af", "pan=mono|c0=0.5*c0+0.5*c1", "-ar", "16000", "-c:a", "pcm_s16le", str(mixed)], check=True)
    model, locked = prepare_model(ROOT / "artifacts/audio-character-timing/models", False)
    modules = load_reviewed_core(ROOT / "artifacts/audio-character-timing/yohane")
    engine = modules[0].Wav2Vec2ForcedAligner(str(model))
    engine.model.eval()
    torch.set_num_threads(4)
    records = []
    for item in manifest["items"]:
        if item["runtime_line"] not in rows:
            continue
        for label, full in (("native", source / "vocal.wav"), ("other", mixed)):
            clip = output / f"row{item['runtime_line']:02d}-{label}.wav"
            cut_wave(full, clip, item["crop_start_ms"], item["crop_end_ms"])
            waveform = read_wave(clip)
            target = output / label
            for name, values, trim in (("vocal", waveform, 0), ("vocal_trim250", waveform[:,4000:-4000], 250)):
                result = align_case(engine, modules, copy.deepcopy(item), values, item["romaji"], name, item["crop_start_ms"] + trim, target)
                records.append({"line": item["runtime_line"], "pair": label, "case": name, "rms": values.square().mean().sqrt().item(), "score": result["mean_token_score"]})
    save(output / "probe.json", {"pv_id": pv, "model": locked, "audio_sha256": digest(audio), "records": records, "state": "原始声道内容诊断，未自动采用，精度未验收"})
    print("逐句声道证据诊断完成，原缓存未修改。")


def main() -> None:
    """指定曲目与行号，在独立目录保存原声道对照。"""
    sys.stdout.reconfigure(encoding="utf-8")
    parser = ChineseParser(description="核对逐句人声证据。")
    # 曲号参数：只读取已有音源和输入清单。
    parser.add_argument("--pv-id", type=int, required=True, help="曲号")
    # 行号参数：逗号分隔的现有歌词行，不新建文本。
    parser.add_argument("--rows", required=True, help="待核对行号")
    # 输出结果目录参数：保存独立声道音频、原始帧与对照报告。
    parser.add_argument("--output-dir", type=Path, required=True, help="诊断产物目录")
    args = parser.parse_args()
    run(args.pv_id, [int(n) for n in args.rows.split(",")], args.output_dir)


if __name__ == "__main__":
    main()
