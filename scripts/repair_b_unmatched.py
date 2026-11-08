#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只重算实际未匹配行，候选门槛、拒绝及英文整词粒度单独留档。"""
import json
from pathlib import Path
import sys
from collections import defaultdict

from align_singing_benchmark import ChineseParser, align_case, digest, load_reviewed_core, prepare_model, read_wave, save
from run_audio_plan_b import ROOT, prepare_song, log, is_running
from export_audio_plan_b_preview import compile_row


def validate(item: dict, a: dict, b: dict) -> tuple[dict,dict]:
    """双裁剪稳定、完整音节、声学支持及英文整词边界均满足才形成修复候选。"""
    if not a.get("kana_units") or len(a["tokens"])!=len(b["tokens"]) or [(t["token"]) for t in a["tokens"]]!=[t["token"] for t in b["tokens"]]:
        raise ValueError("完整token/假名未对应。")
    change=max(abs(x[k]-y[k]) for x,y in zip(a["tokens"],b["tokens"]) for k in ("start_ms","end_ms"))
    if change>100:raise ValueError(f"两种裁剪不稳定：最大差{change:.1f}毫秒，不能当真实误差。")
    if min(a["mean_token_score"],b["mean_token_score"])<.25:
        raise ValueError("整句声学支持偏弱。")
    if a["tokens"][0]["start_ms"]<max(0,item["display_start_ms"]-200):
        raise ValueError("起音明显早于歌词窗，需上下文或前置语气声复核。")
    latin=[]
    for segment in item["reading_segments"]:
        if segment["kind"]!="latin":continue
        begin=sum(len(u["roman"]) for u in item["reading_units"][:segment["first_unit"]])
        end=sum(len(u["roman"]) for u in item["reading_units"][:segment["last_unit"]])
        selected=a["tokens"][begin:end]
        if not selected or min(selected[0]["score"],selected[-1]["score"])<.2 or sum(t["score"] for t in selected)/len(selected)<.25:
            raise ValueError("英文整词边界缺少足够声学支持，不宣称逐字母精度。")
        latin.append({"text":segment["text"],"start_ms":selected[0]["start_ms"],"end_ms":selected[-1]["end_ms"],"granularity":"整词，不是逐字母发音"})
    row={"line":item["runtime_line"],"text":item["text"],"start_ms":item["display_start_ms"],"end_ms":item["display_end_ms"]}
    compiled=compile_row(row,item,a)
    return compiled,{"sensitivity_ms":change,"mean_score":a["mean_token_score"],"latin_words":latin,"first_start_ms":a["tokens"][0]["start_ms"]}


def run(args) -> None:
    """从全库未匹配清单断点批跑，只输出独立修复，不覆盖原缓存或已匹配行。"""
    import os
    import torch
    output=args.output_dir.resolve();output.mkdir(parents=True,exist_ok=True)
    lock=output/"run.lock"
    if lock.exists() and is_running(json.loads(lock.read_text(encoding="utf-8"))["pid"]):
        raise ValueError("本轮补扫已在运行，拒绝重复启动。")
    save(lock,{"pid":os.getpid()})
    try:
        target_file=args.targets_file if args.targets_file else args.audit_dir/"reading-candidates.json"
        candidates=json.loads(target_file.read_text(encoding="utf-8"))["records"]
        selected=defaultdict(set)
        for r in candidates:selected[int(r["pv_id"])].add(int(r["line"]))
        entries=json.loads((args.source_cache/"export-manifest.json").read_text(encoding="utf-8"))["entries"]
        entries={int(r["pv_id"]):r for r in entries}
        tracks=json.loads((ROOT/"artifacts/non-vocal-library-audit/library-audit.json").read_text(encoding="utf-8"))["tracks"]
        tracks={int(r["pv_id"]):r for r in tracks if r.get("in_lyric_cache") and r["variant"]=="默认"}
        model,locked=prepare_model(ROOT/"artifacts/audio-character-timing/models",False)
        modules=load_reviewed_core(ROOT/"artifacts/audio-character-timing/yohane")
        engine=modules[0].Wav2Vec2ForcedAligner(str(model));engine.model.eval();torch.set_num_threads(4)
        accepted,rejected=[],[]
        for index,pv in enumerate(sorted(selected,key=lambda n:(n!=10,n)),1):
            directory=output/"songs"/f"PV{pv:03d}"
            try:
                track=tracks[pv]
                old_path=ROOT/f"artifacts/audio-plan-b/songs/PV{pv:03d}/input-manifest.json"
                old=json.loads(old_path.read_text(encoding="utf-8"))
                mode="native";target=None
                if track["category"]!="active_split_candidate":
                    target=Path(old["full_audio"]["vocal"]);mode=old.get("input_mode","mixed")
                    if mode not in {"mixed","separated"}:mode="mixed"
                manifest=prepare_song(args.source_cache,entries[pv],track,directory,mode,target,selected[pv])
                missing={r["line"]:r["reason"] for r in manifest["unresolved_rows"]}
                for n in selected[pv]:
                    if n in missing:rejected.append({"pv_id":pv,"line":n,"reason":missing[n]})
                for item in manifest["items"]:
                    n=item["runtime_line"];results=directory/"results"
                    signature={"item":item,"model_revision":locked["revision"],"normalizer":digest(ROOT/"scripts/audio_reading_units.py")}
                    signed=directory/f"row{n:02d}-input-lock.json"
                    reusable=signed.exists() and json.loads(signed.read_text(encoding="utf-8"))==signature
                    save(signed,signature)
                    try:
                        clip=Path(item["candidates"][0]["file"]);waveform=read_wave(clip)
                        for label,wave,trim in (("vocal",waveform,0),("vocal_trim250",waveform[:,4000:-4000],250)):
                            p=results/f"row{n:02d}-{label}.json"
                            if not (reusable and p.exists()):
                                align_case(engine,modules,item,wave,item["romaji"],label,item["alignment_offset_ms"]+trim,results)
                        a,b=[json.loads((results/f"row{n:02d}-{label}.json").read_text(encoding="utf-8")) for label in ("vocal","vocal_trim250")]
                        compiled,quality=validate(item,a,b)
                        save(directory/f"row{n:02d}-compiled.json",compiled)
                        accepted.append({"pv_id":pv,"line":n,**quality,"normalization":item["reading_normalization"]})
                    except (OSError,KeyError,ValueError,RuntimeError) as error:
                        rejected.append({"pv_id":pv,"line":n,"reason":str(error)})
                        (directory/f"row{n:02d}-compiled.json").unlink(missing_ok=True)
            except (OSError,KeyError,ValueError,RuntimeError) as error:
                rejected.extend({"pv_id":pv,"line":n,"reason":str(error)} for n in selected[pv])
            save(output/"selection.json",{"state":"独立修复候选，未部署且精度待验收","planned_songs":len(selected),"processed_songs":index,"model":locked,"accepted":accepted,"rejected":rejected})
            log(output,f"补扫{index}/{len(selected)}首完成：PV{pv:03d}，累计{len(accepted)}行候选通过、{len(rejected)}行拒绝。")
        print("未匹配补扫结束，原始及安装文件未修改。")
    finally:
        lock.unlink(missing_ok=True)


def main() -> None:
    """提供可断点的离线全库未匹配补扫命令。"""
    sys.stdout.reconfigure(encoding="utf-8")
    parser=ChineseParser(description="重算可构造完整读音的B未匹配行。")
    # 清单参数：实际安装快照派生，不能以历史覆盖率猜未匹配行。
    parser.add_argument("--audit-dir",type=Path,default=ROOT/"artifacts/b-unmatched-20261101",help="实际未匹配清单目录")
    # 来源缓存参数：已有正文、读音及DSC来源，不新建提取器。
    parser.add_argument("--source-cache",type=Path,default=ROOT/"artifacts/v3-iteration-3/export/cache",help="既有来源缓存")
    # 明确目标参数：追加补扫只处理新恢复的行，避免重复重算先前整批。
    parser.add_argument("--targets-file",type=Path,help="本次明确目标清单JSON")
    # 输出结果目录参数：逐曲独立音频/原帧/候选及拒绝记录。
    parser.add_argument("--output-dir",type=Path,default=ROOT/"artifacts/b-unmatched-20261101/repair",help="补扫结果目录")
    run(parser.parse_args())


if __name__=="__main__":
    main()
