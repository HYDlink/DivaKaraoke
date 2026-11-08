#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""检测逐句分轨失效与重复轮次；仅完整、稳定的声学证据可替换为第一轮。"""
import copy
import itertools
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

from align_singing_benchmark import ChineseParser, align_case, digest, load_reviewed_core, prepare_model, read_wave, save
from run_audio_plan_b import ROOT, cut_wave
from export_audio_plan_b_preview import compile_row
from audit_timing_patterns import read_timing
import character_timing_format as fmt


def letters(text: str) -> str:
    """统一比较罗马字发音序列，不修改歌词或扩写正常音节。"""
    return "".join(re.findall("[a-z']+", text.lower()))


def distance(a: str, b: str) -> int:
    """按编辑距离比较独立贪心声学序列和已知歌词的完整重复候选。"""
    previous = list(range(len(b) + 1))
    for i, left in enumerate(a, 1):
        row = [i]
        for j, right in enumerate(b, 1):
            row.append(min(row[-1] + 1, previous[j] + 1, previous[j - 1] + (left != right)))
        previous = row
    return previous[-1]


def greedy(emission, inverse: dict, blank: int) -> str:
    """不指定歌词地折叠CTC逐帧最大概率，提供独立的重复次数证据。"""
    ids = [int(k) for k, _ in itertools.groupby(emission[0].argmax(-1))]
    return letters("".join(inverse[k] for k in ids if k != blank))


def onset_anchor(emission, inverse: dict, blank: int, expected: str, head_length: int) -> dict:
    """用独立贪心token的半全局匹配定位真实首词，拒绝把前置感叹声强配成首音。"""
    observed, frames = [], []
    cursor = 0
    for token, group in itertools.groupby(emission[0].argmax(-1)):
        length = sum(1 for _ in group)
        value = inverse[int(token)]
        if int(token) != blank and len(value) == 1 and value in "abcdefghijklmnopqrstuvwxyz'":
            observed.append(value); frames.append(cursor)
        cursor += length
    n, m = len(expected), len(observed)
    cost = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        cost[i][0] = i
        for j in range(1, m + 1):
            cost[i][j] = min(cost[i - 1][j] + 1, cost[i][j - 1] + 1,
                             cost[i - 1][j - 1] + (expected[i - 1] != observed[j - 1]))
    j = min(range(m + 1), key=lambda j: cost[n][j])
    i, mapping = n, {}
    while i:
        if j and cost[i][j] == cost[i - 1][j - 1] + (expected[i - 1] != observed[j - 1]):
            if expected[i - 1] == observed[j - 1]:
                mapping[i - 1] = j - 1
            i -= 1; j -= 1
        elif j and cost[i][j] == cost[i][j - 1] + 1:
            j -= 1
        else:
            i -= 1
    count = min(head_length, n)
    if 0 not in mapping or sum(k in mapping for k in range(count)) < count * .66:
        raise ValueError("首词缺少独立的起音token证据，不能绕过前置语气声。")
    return {"frame": frames[mapping[0]], "observed": "".join(observed), "matched_head_letters": sum(k in mapping for k in range(count)), "head_length": count}


def scan(cache: Path, audio: Path, output: Path, inverse: dict, blank: int) -> list[dict]:
    """扫描全部已导出行的极弱整句证据和极弱开头，保留所有筛查理由。"""
    import numpy as np
    result = []
    for timing in sorted(cache.glob("PV*.timing.tsv")):
        pv = int(timing.name[2:timing.name.index(".")])
        directory = audio / "songs" / f"PV{pv:03d}"
        manifest_path = directory / "input-manifest.json"
        if not manifest_path.exists():
            continue
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        items = {r["runtime_line"]: r for r in manifest["items"]}
        for row in read_timing(timing):
            number = row["line"]
            path = directory / "results" / f"row{number:02d}-vocal.json"
            if row["mode"] != "timed" or number not in items or not path.exists():
                continue
            value = json.loads(path.read_text(encoding="utf-8"))
            tokens = value.get("tokens", [])
            if not tokens:
                continue
            first_word = letters(items[number]["romaji"].split()[0])
            head = tokens[:len(first_word)]
            head_score = sum(t["score"] for t in head) / max(1, len(head))
            mean = value.get("mean_token_score", 1)
            if mean >= .12 and (len(first_word) < 2 or head_score >= .08):
                continue
            archive = path.with_suffix(".npz")
            if not archive.exists():
                continue
            emission = np.load(archive)["log_probabilities"]
            observed = greedy(emission, inverse, blank)
            expected = letters(items[number]["romaji"])
            # 明确记录为风险，不能把贪心识别错误直接当缺失发声的事实。
            result.append({"pv_id": pv, "line": number, "mean_score": mean, "head_score": head_score,
                           "greedy": observed, "expected": expected, "weak_whole": mean < .12 and len(observed) < len(expected) * .4,
                           "text": row["text"], "result_sha256": digest(path)})
    save(output / "scan.json", {"state": "全库弱证据风险清单，未自动认定全为错误", "records": result})
    print(f"全库弱证据扫描完成，待复核{len(result)}行。", flush=True)
    return result


def occurrence(engine, modules, item: dict, directory: Path, label: str, offset: float) -> dict:
    """从完整重复路径中提取第一轮，保存所有轮次和原始token，不平均分配时间。"""
    import numpy as np
    import torch
    base = json.loads((directory / f"row{item['runtime_line']:02d}-{label}.json").read_text(encoding="utf-8"))
    emission = np.load(directory / f"row{item['runtime_line']:02d}-{label}.npz")["log_probabilities"]
    inverse = {int(v): k for k, v in engine.tokenizer.get_vocab().items()}
    observed = greedy(emission, inverse, engine.blank)
    expected = letters(item["romaji"])
    candidates = [{"count": n, "distance": distance(observed, expected * n) / max(len(observed), len(expected) * n)} for n in range(1, 9)]
    chosen = min(candidates, key=lambda r: r["distance"])
    if chosen["distance"] > .35 or chosen["count"] > 1 and candidates[0]["distance"] - chosen["distance"] < .15:
        raise ValueError("独立声学序列不能支持唯一可靠的重复轮次。")
    count = chosen["count"]
    anchor = onset_anchor(emission, inverse, engine.blank, expected * count, len(letters(item["romaji"].split()[0])))
    begin_frame = max(0, anchor["frame"] - 1)
    lyrics = modules[1].Lyrics("\n".join([item["romaji"]] * count))
    tokens = engine.tokenize(lyrics.transcript)
    words = modules[0]._align_token_spans(torch.from_numpy(emission[0, begin_frame:]), tokens, blank=engine.blank)
    spans = [s for word in words for s in word]
    labels = [engine.tokenizer.convert_ids_to_tokens(s.token) for s in spans]
    if labels != list(expected * count):
        raise ValueError("重复路径未完整消费全部正常token。")
    ratio = base["yohane_ratio_ms"]
    all_tokens = [{"token": ch, "token_id": s.token, "start_frame": s.start + begin_frame, "end_frame": s.end + begin_frame, "score": float(s.score),
                   "start_ms": offset + (s.start + begin_frame) * ratio, "end_ms": offset + (s.end + begin_frame) * ratio} for ch, s in zip(labels, spans)]
    selected = all_tokens[:len(expected)]
    units, cursor = [], 0
    for unit in item["reading_units"]:
        length = len(unit["roman"])
        units.append({**unit, "start_ms": selected[cursor]["start_ms"], "end_ms": selected[cursor + length - 1]["end_ms"]})
        cursor += length
    if cursor != len(expected):
        raise ValueError("首轮假名单元没有完整消费歌词。")
    return {**base, "tokens": selected, "kana_units": units, "mean_token_score": sum(t["score"] for t in selected) / len(selected),
            "occurrence": {"selected": 1, "count": count, "onset_anchor": anchor, "greedy": observed, "count_candidates": candidates, "all_tokens": all_tokens},
            "audio_input_mode": "另一组原轨，可能含固定歌声与伴奏，不宣称纯人声"}


def run(args) -> None:
    """先全库筛查，再在强证据门槛下修复；不可靠候选保持旧效果并留存原因。"""
    import torch
    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    model, locked = prepare_model(ROOT / "artifacts/audio-character-timing/models", False)
    modules = load_reviewed_core(ROOT / "artifacts/audio-character-timing/yohane")
    engine = modules[0].Wav2Vec2ForcedAligner(str(model))
    engine.model.eval()
    torch.set_num_threads(4)
    inverse = {int(v): k for k, v in engine.tokenizer.get_vocab().items()}
    risks = scan(args.cache_dir, args.audio_dir, output, inverse, engine.blank)
    explicit = {(726,13),(726,14),(55,18),(55,20),(55,22),(55,24),(49,1),(244,11),(244,18)}
    # 用户给出的反例与弱整句风险进入候选实验，其它弱开头先保留审计，避免盲目大规模改写。
    selected = {(r["pv_id"],r["line"]) for r in risks if r["weak_whole"]} | explicit
    if args.scan_only:
        return
    accepted, rejected = [], []
    nonzero_clock = set(json.loads((ROOT / "artifacts/audio-clock-20261028/audit.json").read_text(encoding="utf-8"))["nonzero"])
    for pv in sorted({pv for pv, n in selected}):
        if pv in nonzero_clock:
            rejected.extend({"pv_id":pv,"line":n,"reason":"需复用已修正音乐时钟的输入，禁止回用历史错误裁窗。"} for song,n in selected if song == pv)
            continue
        source = args.audio_dir / "songs" / f"PV{pv:03d}"
        path = source / "input-manifest.json"
        if not path.exists():
            continue
        manifest = json.loads(path.read_text(encoding="utf-8"))
        items = {r["runtime_line"]: r for r in manifest["items"]}
        audio = next(Path(p) for p in manifest["inputs"] if p.endswith(".ogg"))
        directory = output / "songs" / f"PV{pv:03d}"
        directory.mkdir(parents=True, exist_ok=True)
        mixed = directory / "other-pair.wav"
        if not args.reuse_results or not mixed.exists():
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(audio), "-af", "pan=mono|c0=0.5*c0+0.5*c1", "-ar", "16000", "-c:a", "pcm_s16le", str(mixed)], capture_output=True, check=True)
        save(directory / "input-manifest.json", manifest)
        for number in sorted(n for song,n in selected if song == pv):
            try:
                item = copy.deepcopy(items[number])
                baseline = json.loads((source / "results" / f"row{number:02d}-vocal.json").read_text(encoding="utf-8"))
                if baseline["mean_token_score"] >= .12 and (pv,number) not in explicit:
                    raise ValueError("整句原证据足够，不因单纯风险标记切换声道。")
                clip = directory / f"row{number:02d}-other.wav"
                cut_wave(mixed, clip, item["crop_start_ms"], item["crop_end_ms"])
                waveform = read_wave(clip)
                values = []
                for label, wave, trim in (("vocal",waveform,0),("vocal_trim250",waveform[:,4000:-4000],250)):
                    offset = item.get("alignment_offset_ms", item["crop_start_ms"]) + trim
                    if not args.reuse_results or not (directory / "results" / f"row{number:02d}-{label}.npz").exists():
                        align_case(engine, modules, item, wave, item["romaji"], label, offset, directory / "results")
                    value = occurrence(engine, modules, item, directory / "results", label, offset)
                    save(directory / "results" / f"row{number:02d}-{label}-occurrence.json", value)
                    values.append(value)
                a,b = values
                if a["occurrence"]["count"] != b["occurrence"]["count"]:
                    raise ValueError("两种留边的重复次数不一致。")
                shift = max(abs(x[k]-y[k]) for x,y in zip(a["tokens"],b["tokens"]) for k in ("start_ms","end_ms"))
                tail_uncertainty = None
                if shift > 100 and a["occurrence"]["count"] > 1 and a["tokens"][-1]["token"] in "aiueo":
                    # 首轮正常辅音/元音及下一轮起音稳定时，只把尾部持续元音标成不确定；不能隐藏原770ms等差异。
                    front = max(abs(x[k]-y[k]) for x,y in zip(a["tokens"][:-1],b["tokens"][:-1]) for k in ("start_ms","end_ms"))
                    size = len(a["tokens"])
                    next_a, next_b = (v["occurrence"]["all_tokens"][size]["start_ms"] for v in (a,b))
                    if front <= 120 and abs(next_a-next_b) <= 100 and shift <= 1000:
                        tail_uncertainty = {"start_range_ms":[a["tokens"][-1]["start_ms"],b["tokens"][-1]["start_ms"]],
                                            "end_range_ms":[a["tokens"][-1]["end_ms"],b["tokens"][-1]["end_ms"]],
                                            "next_occurrence_start_range_ms":[next_a,next_b],"reason":"首轮正文可映射，尾元音边界未确认"}
                        a["occurrence"]["tail_uncertainty"] = tail_uncertainty
                if (shift > 100 and tail_uncertainty is None) or a["mean_token_score"] < .25:
                    raise ValueError("首轮token不稳定或发音证据偏弱，保留旧效果。")
                # 强原路径仅在重复次数得到独立证据时替换；弱原路径还需明显提高声学支持。
                if a["occurrence"]["count"] == 1 and a["mean_token_score"] < baseline["mean_token_score"] + .15:
                    raise ValueError("新声道未显著优于原路径，保留旧效果。")
                row = {"line":number,"text":item["text"],"start_ms":item["display_start_ms"],"end_ms":item["display_end_ms"]}
                compiled = compile_row(row,item,a)
                save(directory / f"row{number:02d}-compiled.json", compiled)
                accepted.append({"pv_id":pv,"line":number,"count":a["occurrence"]["count"],"sensitivity_ms":shift,"tail_uncertainty":tail_uncertainty,"score":a["mean_token_score"],"first_start_ms":a["tokens"][0]["start_ms"],"first_end_ms":a["tokens"][-1]["end_ms"]})
                print(f"候选通过：PV{pv:03d}第{number}行，检测{a['occurrence']['count']}轮，取第一轮。",flush=True)
            except (ValueError,KeyError,OSError,RuntimeError) as error:
                rejected.append({"pv_id":pv,"line":number,"reason":str(error)})
                print(f"保留旧效果：PV{pv:03d}第{number}行，证据未通过。",flush=True)
            save(output / "selection.json", {"model":locked,"accepted":accepted,"rejected":rejected,"state":"独立候选，声音待验收，尚未安装"})


def main() -> None:
    """指定已安装基线和独立产物目录，全库审计无需人工逐句标注。"""
    sys.stdout.reconfigure(encoding="utf-8")
    parser = ChineseParser(description="逐句声道证据与重复首轮修复。")
    # 缓存参数：只扫描当前已部署基线。
    parser.add_argument("--cache-dir",type=Path,default=ROOT/"artifacts/timing-patterns-20261028/game-preview/cache",help="当前B缓存")
    # 音频目录参数：保留全部原始token与声道，不覆盖原结果。
    parser.add_argument("--audio-dir",type=Path,default=ROOT/"artifacts/audio-plan-b",help="原B音频结果")
    # 输出结果目录参数：独立保存全库风险及逐轮证据。
    parser.add_argument("--output-dir",type=Path,default=ROOT/"artifacts/repeated-onset-20261028/repair",help="审计与修复候选目录")
    # 仅扫描参数：不运行另一声道的候选推理。
    parser.add_argument("--scan-only",action="store_true",help="只生成全库风险清单")
    # 复用参数：仅复用本目录已留存的原始帧，重新验证轮次与首词锚点。
    parser.add_argument("--reuse-results",action="store_true",help="复用本轮原始帧重验候选")
    run(parser.parse_args())


if __name__ == "__main__":
    main()
