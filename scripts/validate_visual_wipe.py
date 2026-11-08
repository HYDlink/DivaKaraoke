#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""自有A/B局部扫光的真实几何审计及旧/P1/P2带声连续回归，不调用MiliKara或模型。"""
import csv
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
from PIL import Image

from align_singing_benchmark import ChineseParser, save
from verify_character_animation import verify

ROOT=Path(__file__).resolve().parents[1]


def read_table(path: Path) -> list[dict]:
    """读取生产C++审计，保留中文字段及实际几何，不在Python重造选择算法。"""
    with path.open(encoding="utf-8-sig",newline="") as stream:
        return list(csv.DictReader(stream,delimiter="\t"))


def summarize(root: Path) -> dict:
    """核对两种分辨率选择一致、解析预算和求值成本，输出独立视觉覆盖。"""
    routes={}
    for route in ["a","b","milikara"]:
        directory=root/("audit-"+route)
        decisions=read_table(directory/"visual-candidates.tsv")
        rows=read_table(directory/"visual-rows.tsv")
        cost=read_table(directory/"visual-cost.tsv")
        anchors=read_table(directory/"visual-anchors.tsv")
        chosen=[]
        for height in ["1080","2160"]:
            chosen.append({(r["曲号"],r["行号"],r["跨度"],r["边界"],r["采用阶段"]) for r in decisions if r["高度"]==height and r["采用阶段"]!="0"})
        if chosen[0]!=chosen[1]:
            raise ValueError("分辨率选择不一致，不能全库推广。")
        selected=[r for r in decisions if r["高度"]=="1080" and r["采用阶段"]!="0"]
        if any(float(r["新增偏移毫秒"])>80.00001 for r in selected):
            raise ValueError("新增显示偏移超过预算。")
        if any(float(r["四次求值P99微秒"])>100 for r in cost):
            raise ValueError("实际求值P99未达到0.1ms目标。")
        records=[]
        for pv in sorted({int(r["曲号"]) for r in rows}):
            original=[r for r in rows if int(r["曲号"])==pv and r["高度"]=="1080"]
            accepted=[r for r in selected if int(r["曲号"])==pv]
            records.append({"pv_id":pv,"lines":len(original),"display_timed":sum(int(r["显示逐字"]) for r in original),"visual_patches":len(accepted),
                            "visual_rows":sorted({int(r["行号"]) for r in accepted}),"maximum_extra_shift_ms":max([float(r["新增偏移毫秒"]) for r in accepted] or [0])})
        routes[route]={"songs":len(records),"visual_patches":len(selected),"visual_rows":sum(len(r["visual_rows"]) for r in records),
                       "p1_patches":sum(r["采用阶段"]=="1" for r in selected),"p2_patches":sum(r["采用阶段"]=="2" for r in selected),
                       "maximum_extra_shift_ms":max([float(r["新增偏移毫秒"]) for r in selected] or [0]),
                       "maximum_four_calls_p99_us":max([float(r["四次求值P99微秒"]) for r in cost] or [0]),"records":records}
        routes[route]["maximum_total_candidate_shift_ms"]=max([abs(float(r["相对候选总偏移毫秒"])) for r in anchors] or [0])
        routes[route]["maximum_ruby_extra_shift_ms"]=max([abs(float(r["新增偏移毫秒"])) for r in anchors if r["类型"]=="注音"] or [0])
    if routes["milikara"]["visual_patches"]:
        raise ValueError("本轮不应依赖或改变MiliKara。")
    result={"status":"真实逐曲字体、1080p/4K一致性及解析预算通过","routes":routes,
            "precision":"仅视觉运动修整，不增加音频精度确认；原始及现有显示时间不改，未命中保持。"}
    save(root/"visual-coverage.json",result)
    text=["# 自有A/B局部视觉后处理覆盖","","仅修整实际命中并通过预算的运动；MiliKara独立保留。不是新增声学对齐覆盖。", "", "|路线|曲数|修整片段|修整行|P1/P2|最大新增偏移ms|四次求值P99上界μs|","|---|---:|---:|---:|---|---:|---:|"]
    for name,r in routes.items():
        text.append(f"|{name}|{r['songs']}|{r['visual_patches']}|{r['visual_rows']}|{r['p1_patches']}/{r['p2_patches']}|{r['maximum_extra_shift_ms']:.3f}|{r['maximum_four_calls_p99_us']:.3f}|")
    text += ["","相对原候选总偏移（包含旧显示修整，不是本轮新增或真实听感误差）："]
    for name,r in routes.items():text.append(f"- {name}：本轮涉及行的所有锚点总偏移最大{r['maximum_total_candidate_shift_ms']:.3f}ms；其中Ruby本轮新增偏移最大{r['maximum_ruby_extra_shift_ms']:.3f}ms。完整逐锚记录见各audit目录visual-anchors.tsv。")
    text += ["","|路线|PVID|原显示逐字行|视觉修整行号|片段数|最大新增偏移ms|","|---|---:|---:|---|---:|---:|"]
    with (root/"visual-coverage.csv").open("w",encoding="utf-8-sig",newline="") as stream:
        writer=csv.writer(stream);writer.writerow(["路线","曲号","显示逐字行","视觉修整行号","片段数","最大新增偏移毫秒"])
        for name,route in routes.items():
            for r in route["records"]:
                values=[name,r["pv_id"],r["display_timed"],",".join(map(str,r["visual_rows"])),r["visual_patches"],r["maximum_extra_shift_ms"]]
                writer.writerow(values);text.append("|"+"|".join(map(str,values))+"|")
    (root/"visual-coverage.md").write_text("\n".join(text)+"\n",encoding="utf-8")
    return result


def compare_case(root: Path, case: dict, height: int) -> dict:
    """同一生产引擎输出旧/P1/P2三路原声回放，逐帧约束改动仅出现在批准区间。"""
    executable=ROOT/"artifacts/performance-investigation/visual-after-replay-build/lyric_performance_replay.exe"
    directory=root/"comparison"/case["name"]/str(height)
    directory.mkdir(parents=True,exist_ok=True)
    variants=[]
    for stage in [0,1,2]:
        target=directory/f"stage{stage}"
        command=[str(executable),str(target),str(ROOT/case["cache"]),str(case["pv"]),f"{case['begin']},{case['end']}","--animation" if height==1080 else "--animation-4k"]
        env={**os.environ,"DIVA_VISUAL_STAGE":str(stage)}
        if case.get("chorus_layout"):env["DIVA_CHORUS_LAYOUT"]=case["chorus_layout"]
        with (directory/f"stage{stage}.log").open("w",encoding="utf-8") as log:
            subprocess.run(command,env=env,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,check=True)
        result=verify(target,ROOT/case["audio"])
        if result["pixel_regressions"]:
            raise ValueError("连续帧出现未解释的像素倒退。")
        variants.append(result)
    decisions=read_table(root/("audit-"+case["route"])/"visual-candidates.tsv")
    patches=[r for r in decisions if int(r["曲号"])==case["pv"] and int(r["高度"])==height and r["采用阶段"]!="0"]
    with (directory/"stage0/frames.csv").open(encoding="utf-8") as stream:
        frames=list(csv.DictReader(stream))
    changed=[0,0]
    for n,frame in enumerate(frames):
        name=f"frame-{n:06d}.png";time=int(frame["time_ms"])
        old=np.asarray(Image.open(directory/"stage0"/name).convert("RGB"))
        for stage in [1,2]:
            now=np.asarray(Image.open(directory/f"stage{stage}"/name).convert("RGB"))
            if not np.array_equal(old,now):
                changed[stage-1]+=1
                if not any(int(r["采用阶段"])<=stage and int(r["开始"])-2<=time<=int(r["结束"])+2 for r in patches):
                    raise ValueError("未选择的区间像素改变，停止推广。")
    if case.get("must_change") and not changed[1]:
        raise ValueError("应修整的实际例子没有任何可见差异。")
    if not case.get("must_change") and changed[1]:
        raise ValueError("保护样本不应改变。")
    # 拼屏只裁去空白；三路原分辨率、同轨视频仍单独保留，声音取旧显示同一音轨。
    filters=[]
    for stage in range(3):
        filters.append(f"[{stage}:v]crop=iw:trunc(ih*0.45/2)*2:0:trunc(ih*0.55/2)*2[v{stage}]")
    filters.append("[v0][v1][v2]vstack=inputs=3[v]")
    command=["ffmpeg","-v","error","-y"]
    for stage in range(3):command += ["-i",str(directory/f"stage{stage}/preview.mp4")]
    command += ["-filter_complex",";".join(filters),"-map","[v]","-map","0:a:0","-c:v","libx264","-preset","veryfast","-crf","18","-c:a","copy",str(directory/"comparison.mp4")]
    subprocess.run(command,check=True)
    result={"case":case,"height":height,"frames":len(frames),"changed_frames_p1":changed[0],"changed_frames_p2":changed[1],
            "outside_approved_intervals_unchanged":True,"comparison":str((directory/"comparison.mp4").resolve()),"listening":"声音/自然感未人工验收"}
    save(directory/"comparison-validation.json",result)
    print(f"对照通过：{case['name']}，{height}p，P2改变{changed[1]}帧，片段外保持。",flush=True)
    return result


def main() -> int:
    """执行真实审计汇总及六组带声对照；输出都留在独立实验目录。"""
    sys.stdout.reconfigure(encoding="utf-8")
    parser=ChineseParser(description="自有视觉后处理自动回归，不运行模型或MiliKara。",add_help=False,usage="%(prog)s [选项]")
    parser._optionals.title="选项"
    parser.add_argument("-h","--help",action="help",help="显示帮助")
    # 输出根目录参数：保存实际审计、三路动画和验证，不覆盖歌词文件。
    parser.add_argument("--output-dir",type=Path,default=ROOT/"artifacts/visual-wipe-20261027",help="既有生产审计及本轮输出目录")
    # 只汇总参数：已完成对照后重新生成覆盖，避免重复渲染。
    parser.add_argument("--summary-only",action="store_true",help="只核对和汇总已生成的生产审计")
    args=parser.parse_args();root=args.output_dir.resolve();result=summarize(root)
    if not args.summary_only:
        b="artifacts/audio-plan-b-display-20261026/game-preview/cache";a="artifacts/v3-iteration-3/export/cache"
        cases=[{"name":"dear","route":"b","pv":45,"cache":b,"begin":46350,"end":46850},
               {"name":"pv261-protected","route":"b","pv":261,"cache":b,"begin":192300,"end":193200},
               {"name":"pv809-protected","route":"b","pv":809,"cache":b,"begin":90750,"end":91250},
               {"name":"pv008-weak","route":"b","pv":8,"cache":b,"begin":80900,"end":81400,"must_change":True},
               {"name":"pv220-chorus","route":"b","pv":220,"cache":b,"begin":167950,"end":168450,"must_change":True},
               {"name":"pv261-a-weak","route":"a","pv":261,"cache":a,"begin":132500,"end":132950,"must_change":True}]
        for case in cases:case["audio"]=f"artifacts/audio-plan-b/songs/PV{case['pv']:03d}/vocal.wav"
        save(root/"comparison-inputs.json",cases)
        result["comparisons"]=[compare_case(root,case,height) for case in cases for height in [1080,2160]]
        save(root/"validation.json",result)
    print("视觉后处理自动验证结束；原时间、人工记录和音频精度统计保持。")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
