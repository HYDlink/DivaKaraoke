#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""扫描数字未匹配行，比较完整读法的双裁剪声学证据，独立导出候选。"""
import copy
import json
from itertools import product
from pathlib import Path
import re
import sys
import math

from align_singing_benchmark import ChineseParser, align_case, digest, load_reviewed_core, prepare_model, read_wave, save
from audio_reading_units import build
from audit_timing_patterns import read_timing
from repair_b_unmatched import validate
from run_audio_plan_b import ROOT, prepare_song, log
from align_audio_plan_b_continuous import align_song


def scan(cache: Path, output: Path) -> list[dict]:
    """全库只读检查数字行，保留成功行并列出可补扫与仍缺来源的行。"""
    records = []
    for path in sorted(cache.glob("PV*.timing.tsv")):
        prefix = path.name.split(".")[0]
        audit = json.loads((cache / (prefix + ".ruby.audit.json")).read_text(encoding="utf-8"))
        readings = {r["runtime_index"]: r for r in audit["rows"] if r.get("runtime_index")}
        for row in read_timing(path):
            if not re.search(r"[0-9０-９]", row["text"]):
                continue
            record = {"pv_id": int(prefix[2:]), "line": row["line"], "text": row["text"], "original_mode": row["mode"]}
            try:
                if row["mode"] == "timed":
                    record["status"] = "已有时间保持"
                else:
                    prepared = build(readings[row["line"]])
                    if not prepared["number_candidates"]:
                        raise ValueError("没有需要内部展开的裸数字来源；需另查拒绝原因。")
                    record.update(status="可补扫", number_candidates=prepared["number_candidates"])
            except (ValueError, KeyError) as error:
                record.update(status="保持回退", reason=str(error))
            records.append(record)
    save(output / "number-scan.json", {"records": records, "scope": "仅数字行，不覆盖原成功时间"})
    print(f"数字扫描：{len(records)}行，其中{sum(r['status']=='可补扫' for r in records)}行可进行读法声学比较。", flush=True)
    return records


def number_score(item: dict, audio: dict) -> float:
    """只计算数字范围内的原token评分，避免长句其它词掩盖数字误读。"""
    values = []
    for segment in item["reading_segments"]:
        if segment["kind"] != "number":
            continue
        start = sum(len(u["roman"]) for u in item["reading_units"][:segment["first_unit"]])
        end = sum(len(u["roman"]) for u in item["reading_units"][:segment["last_unit"]])
        tokens = audio["tokens"][start:end]
        if not tokens:
            raise ValueError("数字范围没有完整声学token。")
        values.append(sum(t["score"] for t in tokens) / len(tokens))
    return min(values)


def choose(evidence: list[dict]) -> dict:
    """比较同波形完整CTC序列概率，避免按字母平均分偏爱漏音的短读法。"""
    import numpy as np
    import torch
    torch.set_num_threads(4)
    references = {}
    for value in evidence:
        trial = Path(value["trial"])
        contextual = (trial / "results").exists()
        scores = []
        for label in ("vocal", "vocal_trim250"):
            path = trial / (label + ".emission.npz") if contextual else trial / (f"row{value['item']['runtime_line']:02d}-{label}.npz")
            probs = np.load(path)["log_probabilities"]
            if label in references and not np.allclose(probs, references[label], atol=1e-5, rtol=1e-5):
                raise ValueError("竞争读法没有使用相同声学概率帧，禁止比较。")
            references[label] = probs
            if contextual:
                ids = [t["token_id"] for file in sorted((trial / "results").glob("row*-" + label + ".json"), key=lambda p:int(p.name[3:p.name.index("-")])) for t in json.loads(file.read_text(encoding="utf-8"))["tokens"]]
            else:
                ids = [t["token_id"] for t in value["audio" if label == "vocal" else "trim"]["tokens"]]
            # 空白编号读取固定模型配置，不能假设为零或修改第三方实现。
            model = json.loads((ROOT / "artifacts/audio-character-timing/models/model-lock.json").read_text(encoding="utf-8"))
            blank = json.loads((Path(model["snapshot"]) / "config.json").read_text(encoding="utf-8"))["pad_token_id"]
            tensor = torch.from_numpy(probs).transpose(0, 1)
            loss = torch.nn.functional.ctc_loss(tensor, torch.tensor(ids), torch.tensor([tensor.shape[0]]), torch.tensor([len(ids)]), blank=blank, reduction="sum")
            scores.append(-float(loss))
        value["ctc_log_likelihood"] = scores
    winner = max(evidence, key=lambda r:r["ctc_log_likelihood"][0])
    if winner is not max(evidence, key=lambda r:r["ctc_log_likelihood"][1]):
        raise ValueError("两种裁剪选择了不同数字读法。")
    competitors = [r for r in evidence if r is not winner]
    advantage = min(winner["ctc_log_likelihood"][i]-max(r["ctc_log_likelihood"][i] for r in competitors) for i in range(2)) if competitors else None
    if winner["number_score"] < .25 or (advantage is not None and advantage < math.log(10)):
        raise ValueError("数字完整序列概率或竞争优势不足，保持回退。")
    winner["audio"]["number_reading_verified"] = {"variant":winner["variant"],"number_score":winner["number_score"],"ctc_log_likelihood":winner["ctc_log_likelihood"],"minimum_log_advantage":advantage,"criterion":"同波形双裁剪完整CTC概率，竞争读法至少10倍支持；非真实精度保证"}
    return winner


def rescore(output: Path) -> None:
    """复用既有概率帧重评数字读法，不重复占GPU推理或改原始结果。"""
    accepted, rejected = [], []
    for path in sorted((output / "songs").glob("PV*/row*-comparison.json")):
        directory = path.parent
        pv = int(directory.name[2:]); n = int(path.name[3:5])
        evidence = json.loads(path.read_text(encoding="utf-8"))
        try:
            if not evidence: raise ValueError("没有完整竞争读法原始结果。")
            best = choose(evidence)
            compiled, quality = validate(best["item"], best["audio"], best["trim"])
            compiled_path = directory / f"row{n:02d}-compiled.json"
            save(compiled_path, compiled)
            manifest = json.loads((directory / "input-manifest.json").read_text(encoding="utf-8"))
            chosen = directory / f"row{n:02d}-chosen-manifest.json"
            save(chosen, {**manifest,"items":[best["item"]]})
            accepted.append({"pv_id":pv,"line":n,"path":str(compiled_path),"input_manifest":str(chosen),"number_evidence":best["audio"]["number_reading_verified"],**quality})
        except (ValueError, KeyError, OSError, RuntimeError) as error:
            rejected.append({"pv_id":pv,"line":n,"reason":str(error)})
        save(directory / f"row{n:02d}-posterior-comparison.json", evidence)
    save(output / "selection.json", {"state":"完整CTC概率数字候选，未部署，精度待验收","accepted":accepted,"rejected":rejected})
    print(f"数字完整概率重评：{len(accepted)}行通过、{len(rejected)}行保持回退。", flush=True)


def run(args) -> None:
    """每种完整读法独立推理，两种裁剪及竞争读法均检查后才采用。"""
    import torch
    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    if args.rescore_only:
        rescore(output)
        return
    records = scan(args.cache_dir, output)
    selected = [r for r in records if r["status"] == "可补扫"]
    entries = {int(r["pv_id"]): r for r in json.loads((args.source_cache / "export-manifest.json").read_text(encoding="utf-8"))["entries"]}
    tracks = {int(r["pv_id"]): r for r in json.loads((ROOT / "artifacts/non-vocal-library-audit/library-audit.json").read_text(encoding="utf-8"))["tracks"] if r.get("in_lyric_cache") and r["variant"] == "默认"}
    model, locked = prepare_model(ROOT / "artifacts/audio-character-timing/models", False)
    modules = load_reviewed_core(ROOT / "artifacts/audio-character-timing/yohane")
    engine = modules[0].Wav2Vec2ForcedAligner(str(model)); engine.model.eval(); torch.set_num_threads(4)
    accepted, rejected = [], []
    for pv in sorted({r["pv_id"] for r in selected}, key=lambda v: (v != 57, v)):
        directory = output / "songs" / f"PV{pv:03d}"
        targets = {r["line"] for r in selected if r["pv_id"] == pv}
        try:
            old = json.loads((ROOT / f"artifacts/audio-plan-b/songs/PV{pv:03d}/input-manifest.json").read_text(encoding="utf-8"))
            track = tracks[pv]
            mode, target = "native", None
            if track["category"] != "active_split_candidate":
                mode = old.get("input_mode", "mixed")
                if mode not in {"mixed", "separated"}: mode = "mixed"
                target = Path(old["full_audio"]["vocal"])
            manifest = prepare_song(args.source_cache, entries[pv], track, directory, mode, target, targets)
            readings = {r["runtime_index"]: r for r in json.loads((args.cache_dir / f"PV{pv:03d}.ruby.audit.json").read_text(encoding="utf-8"))["rows"] if r.get("runtime_index")}
            full = read_wave(Path(manifest["full_audio"]["vocal"])) if args.context else None
            for item in manifest["items"]:
                n = item["runtime_line"]
                evidence = []
                try:
                    nums = item["number_candidates"]
                    variants = list(product(*(r["alternatives"] for r in nums)))
                    if len(variants) > 32: raise ValueError("完整数字组合超过32种，需额外来源。")
                    for index, variant in enumerate(variants):
                        trial = directory / f"row{n:02d}-trial{index:02d}"
                        trial.mkdir(parents=True, exist_ok=True)
                        current = {**item, **build(readings[n], {r["start"]: v for r, v in zip(nums, variant)})}
                        window = []
                        if args.context:
                            for line in range(max(1, n-args.context_radius), min(manifest["line_count"], n+args.context_radius)+1):
                                neighbor = copy.deepcopy(readings[line])
                                neighbor["romaji"] = current["romaji"] if line == n else build(neighbor)["romaji"]
                                window.append(neighbor)
                            rows = {r["line"]:r for r in read_timing(args.cache_dir / f"PV{pv:03d}.timing.tsv")}
                            offset = manifest["audio_clock"]["offset_ms"]
                            first = max(0, round((rows[window[0]["runtime_index"]]["start"]-500-offset)*16))
                            last = min(full.shape[1], round((rows[window[-1]["runtime_index"]]["end"]+500-offset)*16))
                            if last-first > 640000: raise ValueError("完整相邻行窗超过40秒，保持回退。")
                        signature = {"item": current, "context": window, "model": locked["revision"], "runner": digest(Path(__file__)), "normalizer":digest(ROOT/"scripts/audio_reading_units.py"),"numbers":digest(ROOT/"scripts/audio_number_reading.py")}
                        lock = trial / "input-lock.json"
                        reusable = lock.exists() and json.loads(lock.read_text(encoding="utf-8")) == signature
                        save(lock, signature)
                        for label, trim in (("vocal", 0), ("vocal_trim250", 250)):
                            path = (trial / "results" if args.context else trial) / f"row{n:02d}-{label}.json"
                            if not (reusable and path.exists()):
                                wave = full[:,first:last] if args.context else read_wave(Path(item["candidates"][0]["file"]))
                                if trim: wave = wave[:, 4000:-4000]
                                if args.context:
                                    align_song(engine, modules, {**manifest,"items":[current]}, window, wave, label, first/16+offset+trim, trial, True)
                                else:
                                    align_case(engine, modules, current, wave, current["romaji"], label, item["alignment_offset_ms"] + trim, trial)
                        results = trial / "results" if args.context else trial
                        a, b = [json.loads((results / f"row{n:02d}-{label}.json").read_text(encoding="utf-8")) for label in ("vocal", "vocal_trim250")]
                        score = min(number_score(current, a), number_score(current, b))
                        evidence.append({"variant": variant, "number_score": score, "item": current, "audio": a, "trim": b, "trial": str(trial)})
                    best = choose(evidence)
                    compiled, quality = validate(best["item"], best["audio"], best["trim"])
                    path = directory / f"row{n:02d}-compiled.json"
                    save(path, compiled)
                    # 输入清单保留实际采用的读法，不用默认候选冒充最终发音。
                    chosen = directory / f"row{n:02d}-chosen-manifest.json"
                    save(chosen, {**manifest, "items": [best["item"]]})
                    accepted.append({"pv_id": pv, "line": n, "path": str(path), "input_manifest": str(chosen), "number_evidence": best["audio"]["number_reading_verified"], **quality})
                    log(output, f"PV{pv:03d}第{n}行数字候选通过：{'、'.join(best['variant'])}。")
                except (ValueError, KeyError, OSError, RuntimeError) as error:
                    rejected.append({"pv_id": pv, "line": n, "reason": str(error)})
                    log(output, f"PV{pv:03d}第{n}行保持回退：{error}")
                save(directory / f"row{n:02d}-comparison.json", evidence)
                save(output / "selection.json", {"state": "数字声学独立候选，未部署，精度待验收", "model": locked, "accepted": accepted, "rejected": rejected})
            for row in manifest["unresolved_rows"]:
                rejected.append({"pv_id": pv, "line": row["line"], "reason": row["reason"]})
        except (ValueError, KeyError, OSError, RuntimeError) as error:
            rejected.extend({"pv_id": pv, "line": n, "reason": str(error)} for n in targets)
        save(output / "selection.json", {"state": "数字声学独立候选，未部署，精度待验收", "model": locked, "accepted": accepted, "rejected": rejected})
    print(f"数字补扫结束：{len(accepted)}行候选通过、{len(rejected)}行保持回退。", flush=True)


def main() -> None:
    """使用已有本地GPU与音轨生成数字候选，不联网、不改安装文件。"""
    sys.stdout.reconfigure(encoding="utf-8")
    parser = ChineseParser(description="方案B数字读法全库补扫。")
    # 缓存参数：本轮冻结的实际安装B、正文和注音。
    parser.add_argument("--cache-dir", type=Path, required=True, help="实际安装快照缓存")
    # 来源参数：复用已有DSC/SRT/音轨清单，不重新提取。
    parser.add_argument("--source-cache", type=Path, default=ROOT / "artifacts/v3-iteration-3/export/cache", help="既有来源缓存")
    # 输出结果目录参数：保存原始声学数据、各读法比较与独立候选。
    parser.add_argument("--output-dir", type=Path, required=True, help="数字补扫产物目录")
    # 上下文参数：使用完整相邻歌词约束数字行，逐句路径不稳定时独立验证。
    parser.add_argument("--context", action="store_true", help="使用完整相邻行声学窗")
    # 上下文半径参数：扩大完整歌词证据，但仍受40秒音频上限约束。
    parser.add_argument("--context-radius", type=int, choices=(1,2,3), default=1, help="目标行前后各保留几行完整歌词")
    # 重评参数：复用已落盘的所有读法与概率帧，只在CPU比较完整CTC序列。
    parser.add_argument("--rescore-only", action="store_true", help="只重评既有原始数字证据")
    run(parser.parse_args())


if __name__ == "__main__":
    main()
