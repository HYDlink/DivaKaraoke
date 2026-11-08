#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用完整相邻歌词短窗复核裁剪敏感行，不占用整曲注意力矩阵的显存。"""
import copy
import json
from pathlib import Path
import sys
from collections import defaultdict

from align_singing_benchmark import ChineseParser,digest,load_reviewed_core,prepare_model,read_wave,save
from align_audio_plan_b_continuous import align_song
from repair_b_unmatched import validate
from audio_reading_units import build
from run_audio_plan_b import ROOT,log,is_running
import build_character_timeline as source


def run(args) -> None:
    """同一句的正常词全部保留，失败原行不改；只采用独立上下文中通过原门槛的结果。"""
    import os
    import torch
    root=args.output_dir.resolve();root.mkdir(parents=True,exist_ok=True)
    lock=root/"run.lock"
    if lock.exists() and is_running(json.loads(lock.read_text(encoding="utf-8"))["pid"]):
        raise ValueError("同一短上下文批次正在运行。")
    save(lock,{"pid":os.getpid()})
    try:
        plan=json.loads((args.repair_dir/"selection.json").read_text(encoding="utf-8"))
        selected=defaultdict(set)
        # 已明确放弃的重复/无声证据行，不能被普通上下文复核偷偷重新启用。
        history=json.loads((ROOT/"artifacts/repeated-onset-20261028/game-preview/patch-manifest.json").read_text(encoding="utf-8"))
        protected={(r["pv_id"],r["line"]) for r in history["changes"] if r["mode"]=="fallback"}
        for r in plan["rejected"]:
            pv,n=int(r["pv_id"]),int(r["line"])
            if (pv,n) in protected:continue
            path=args.repair_dir/"songs"/f"PV{pv:03d}"/"results"/f"row{n:02d}-vocal.json"
            if path.exists() and json.loads(path.read_text(encoding="utf-8")).get("mean_token_score",0)>=.25:
                selected[pv].add(n)
        model,locked=prepare_model(ROOT/"artifacts/audio-character-timing/models",False)
        modules=load_reviewed_core(ROOT/"artifacts/audio-character-timing/yohane")
        engine=modules[0].Wav2Vec2ForcedAligner(str(model));engine.model.eval();torch.set_num_threads(4)
        accepted,rejected=[],[]
        total=sum(map(len,selected.values()));processed=0
        for pv in sorted(selected,key=lambda n:(n!=10,n)):
            directory=args.repair_dir/"songs"/f"PV{pv:03d}"
            manifest=json.loads((directory/"input-manifest.json").read_text(encoding="utf-8"))
            items={r["runtime_line"]:r for r in manifest["items"]}
            timeline=json.loads((args.source_cache/f"PV{pv:03d}.json").read_text(encoding="utf-8"))
            rows=source.read_srt_binding(args.source_cache/f"PV{pv:03d}.json",timeline)
            audit=json.loads((args.source_cache/f"PV{pv:03d}.ruby.audit.json").read_text(encoding="utf-8"))
            readings=sorted([r for r in audit["rows"] if r.get("runtime_index")],key=lambda r:r["runtime_index"])
            full_path=Path(manifest["full_audio"]["vocal"]);full=read_wave(full_path);full_hash=digest(full_path)
            offset=manifest["audio_clock"]["offset_ms"]
            for number in sorted(selected[pv]):
                processed+=1
                target=root/"songs"/f"PV{pv:03d}"/f"row{number:02d}-context";target.mkdir(parents=True,exist_ok=True)
                try:
                    item=items[number]
                    index=next(i for i,r in enumerate(readings) if r["runtime_index"]==number)
                    window=copy.deepcopy(readings[max(0,index-1):min(len(readings),index+2)])
                    while len(window)>1:
                        start=rows[window[0]["runtime_index"]-1]["start_ms"]-500
                        end=rows[window[-1]["runtime_index"]-1]["end_ms"]+500
                        if end-start<=40000:break
                        if window[0]["runtime_index"]!=number:window.pop(0)
                        else:window.pop()
                    if len(window)<2:raise ValueError("完整相邻歌词窗超过40秒，需独立长段结构复核。")
                    for reading in window:
                        if not reading.get("romaji"):raise ValueError("上下文缺少完整已知文本，未删除该行。")
                        try:reading["romaji"]=build(reading)["romaji"]
                        except ValueError:pass
                        if reading["runtime_index"] in items:
                            reading["romaji"]=items[reading["runtime_index"]]["romaji"]
                    first=max(0,round((start-offset)*16));last=min(full.shape[1],round((end-offset)*16))
                    waveform=full[:,first:last]
                    signature={"window":window,"audio_sha256":full_hash,"first_sample":first,"last_sample":last,"model":locked["revision"],"runner":digest(Path(__file__))}
                    signed=target/"input-lock.json"
                    reusable=signed.exists() and json.loads(signed.read_text(encoding="utf-8"))==signature
                    save(signed,signature)
                    for label,wave,trim in (("vocal",waveform,0),("vocal_trim250",waveform[:,4000:-4000],250)):
                        path=target/"results"/f"row{number:02d}-{label}.json"
                        if not (reusable and path.exists()):
                            align_song(engine,modules,manifest,window,wave,label,first/16+offset+trim,target,True)
                    a,b=[json.loads((target/"results"/f"row{number:02d}-{label}.json").read_text(encoding="utf-8")) for label in ("vocal","vocal_trim250")]
                    compiled,quality=validate(item,a,b)
                    save(target/"compiled.json",compiled)
                    accepted.append({"pv_id":pv,"line":number,"path":str(target/"compiled.json"),"input_manifest":str(directory/"input-manifest.json"),**quality})
                except (OSError,ValueError,KeyError,StopIteration,RuntimeError) as error:
                    rejected.append({"pv_id":pv,"line":number,"reason":str(error)})
                    (target/"compiled.json").unlink(missing_ok=True)
                    torch.cuda.empty_cache()
                save(root/"selection.json",{"state":"短上下文独立候选，未部署，精度待验收","planned_rows":total,"processed_rows":processed,"model":locked,"accepted":accepted,"rejected":rejected})
                if processed%10==0 or pv==10:log(root,f"短窗复核{processed}/{total}行，累计通过{len(accepted)}行；当前PV{pv:03d}第{number}行。")
        print("短上下文复核结束，未修改安装文件。")
    finally:
        lock.unlink(missing_ok=True)


def main() -> None:
    """接收上一轮候选目录，保留断点和逐行失败原因。"""
    sys.stdout.reconfigure(encoding="utf-8")
    parser=ChineseParser(description="未匹配行的短上下文声学复核。")
    # 输入修复目录参数：只复核已存在但裁剪敏感的候选。
    parser.add_argument("--repair-dir",type=Path,default=ROOT/"artifacts/b-unmatched-20261101/repair",help="逐行补扫目录")
    # 来源缓存参数：提供相邻完整行及原始读音。
    parser.add_argument("--source-cache",type=Path,default=ROOT/"artifacts/v3-iteration-3/export/cache",help="既有歌词来源缓存")
    # 输出结果目录参数：每个目标行独立保存窗口、原始帧和结果。
    parser.add_argument("--output-dir",type=Path,default=ROOT/"artifacts/b-unmatched-20261101/context-windows",help="短窗复核结果目录")
    run(parser.parse_args())


if __name__=="__main__":
    main()
