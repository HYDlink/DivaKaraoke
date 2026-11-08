#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""仅在完整单词声学路径更强、双留边稳定且符合行窗时融合整曲上下文。"""
import copy
import json
from pathlib import Path
import re
import sys

from align_singing_benchmark import ChineseParser, save, digest
from export_audio_plan_b_preview import compile_row
from run_audio_plan_b import ROOT


def merge(item: dict, original: dict, a: dict, b: dict) -> tuple[dict, list]:
    """整词选择原始token证据，不插值、不均分、不混进相邻行词语。"""
    expected = [t["token"] for t in original["tokens"]]
    if any([t["token"] for t in v["tokens"]] != expected for v in (a,b)):
        raise ValueError("完整文本token不一致，不能融合。")
    tokens = copy.deepcopy(original["tokens"])
    selected, position = [], 0
    for word in item["romaji"].split():
        word = "".join(re.findall("[a-z']+", word.lower()))
        end = position + len(word)
        x,y,z = (v["tokens"][position:end] for v in (original,a,b))
        if not x:
            continue
        change = max(abs(t[k]-u[k]) for t,u in zip(y,z) for k in ("start_ms","end_ms"))
        old_score = sum(t["score"] for t in x)/len(x)
        new_score = sum(t["score"] for t in y)/len(y)
        if change <= 100 and new_score >= old_score + .05 and y[0]["start_ms"] >= item["display_start_ms"]-200 and y[-1]["end_ms"] <= item["display_end_ms"]+200:
            tokens[position:end] = copy.deepcopy(y)
            selected.append({"word":word,"first_token":position,"end_token":end,"old_score":old_score,"new_score":new_score,"sensitivity_ms":change})
        position = end
    if position != len(tokens) or any(x["end_ms"] > y["start_ms"] for x,y in zip(tokens,tokens[1:])):
        raise ValueError("整词候选融合后消费不完整或发生交叠，保留原行。")
    result = copy.deepcopy(original)
    result["tokens"] = tokens
    result["kana_units"] = []
    position = 0
    for unit in item["reading_units"]:
        end = position + len(unit["roman"])
        result["kana_units"].append({**unit,"start_ms":tokens[position]["start_ms"],"end_ms":tokens[end-1]["end_ms"]})
        position = end
    result["context_word_selection"] = selected
    return result, selected


def run(pv: int, context: Path, output: Path) -> None:
    """对有完整整曲对照的每一行自动评估，保留全部采用与拒绝理由。"""
    source = ROOT/f"artifacts/audio-plan-b/songs/PV{pv:03d}"
    contextual = context/"songs"/f"PV{pv:03d}"
    manifest = json.loads((source/"input-manifest.json").read_text(encoding="utf-8"))
    output.mkdir(parents=True,exist_ok=True)
    records = []
    for item in manifest["items"]:
        n=item["runtime_line"]
        try:
            original=json.loads((source/"results"/f"row{n:02d}-vocal.json").read_text(encoding="utf-8"))
            a,b=[json.loads((contextual/"results"/f"row{n:02d}-{label}.json").read_text(encoding="utf-8")) for label in ("vocal","vocal_trim250")]
            if a.get("audio_to_pv_ms",0) != original.get("audio_to_pv_ms",0):
                raise ValueError("两条证据的音频时钟不同，禁止融合。")
            result,words=merge(item,original,a,b)
            if not words:
                raise ValueError("没有更强且稳定的完整词，保持原行。")
            row={"line":n,"text":item["text"],"start_ms":item["display_start_ms"],"end_ms":item["display_end_ms"]}
            compiled=compile_row(row,item,result)
            save(output/f"row{n:02d}-compiled.json",compiled)
            save(output/f"row{n:02d}-evidence.json",result)
            records.append({"line":n,"status":"候选通过","words":words})
        except (ValueError,KeyError,OSError) as error:
            records.append({"line":n,"status":"保持原行","reason":str(error)})
    save(output/"selection.json",{"pv_id":pv,"manifest_sha256":digest(source/"input-manifest.json"),"records":records,"precision":"完整词声学候选，听感未验收"})
    print(f"PV{pv:03d}整词证据融合：{sum(r['status']=='候选通过' for r in records)}行候选，未改安装数据。")


def main() -> None:
    """指定已有整曲证据，独立输出词级融合及正文/Ruby消费验证结果。"""
    sys.stdout.reconfigure(encoding="utf-8")
    parser=ChineseParser(description="融合有独立支持的完整词声学路径。")
    # 曲号参数：处理已经生成整曲对照的曲目。
    parser.add_argument("--pv-id",type=int,default=244,help="曲号")
    # 上下文参数：完整歌词两种留边的整曲原始结果。
    parser.add_argument("--context-dir",type=Path,default=ROOT/"artifacts/repeated-onset-20261028/context",help="整曲上下文目录")
    # 输出结果目录参数：每行完整token、采用词和编译后的独立候选。
    parser.add_argument("--output-dir",type=Path,default=ROOT/"artifacts/repeated-onset-20261028/pv244-word-context",help="融合结果目录")
    args=parser.parse_args();run(args.pv_id,args.context_dir,args.output_dir)


if __name__=="__main__":
    main()
