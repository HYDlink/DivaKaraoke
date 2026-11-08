#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从实际验证缓存同步固定覆盖入口，保持A/B及既有MiliKara分别统计，不依赖工作台。"""
import csv
import hashlib
import json
from pathlib import Path
import shutil
import sys
import time

from align_singing_benchmark import ChineseParser, save
from summarize_character_timing import summarize as summarize_a

ROOT=Path(__file__).resolve().parents[1]


def scan(cache: Path) -> dict:
    """直接核对旁路绑定及实际句号，不加载任何第三方对齐器或服务。"""
    records=[]
    for path in sorted(cache.glob("PV*.timing.tsv")):
        rows=[line.split("\t") for line in path.read_text(encoding="utf-8").splitlines()]
        meta=rows[0];prefix=path.name.removesuffix(".timing.tsv")
        for suffix,index in [(".srt",6),(".ruby.tsv",7)]:
            if hashlib.sha256((cache/(prefix+suffix)).read_bytes()).hexdigest()!=meta[index]:
                raise ValueError("覆盖统计遇到正文/注音哈希失配。")
        lines=[r for r in rows if r[0]=="LINE"];timed=[int(r[1]) for r in lines if r[4]=="timed"]
        if len(lines)!=int(meta[3]):raise ValueError("覆盖统计行数失配。")
        records.append({"pv_id":int(meta[2]),"lines":len(lines),"timed":len(timed),"timed_rows":timed,"source_sha256":hashlib.sha256(path.read_bytes()).hexdigest()})
    return {"songs":len(records),"songs_with_any":sum(r["timed"]>0 for r in records),"lines":sum(r["lines"] for r in records),"timed":sum(r["timed"] for r in records),"records":records,"cache":str(cache.resolve()),"precision_verified_lines":0}


def summarize(root: Path, b_cache: Path | None = None, state: str = "部署基线", expected_b_timed: int = 8567) -> dict:
    """把本轮真实几何/运动结果与不变的原始覆盖合并，历史报告先备份。"""
    fixed=ROOT/"artifacts/v3-library";visual=json.loads((root/"visual-coverage.json").read_text(encoding="utf-8"))
    caches={"A口型":ROOT/"artifacts/v3-iteration-3/export/cache","B音频":ROOT/"artifacts/audio-plan-b-display-20261026/game-preview/cache","MiliKara":ROOT/"artifacts/milikara/candidate/cache"}
    if b_cache is not None:
        caches["B音频"] = b_cache.resolve()
    batch=root/"fixed-coverage";batch.mkdir(parents=True,exist_ok=True)
    result=summarize_a(caches["A口型"],batch);titles={r["pv_id"]:r["title"] for r in result["records"]}
    routes={name:scan(cache) for name,cache in caches.items()}
    for name,route in routes.items():
        key={"A口型":"a","B音频":"b","MiliKara":"milikara"}[name];actual={r["pv_id"]:r for r in visual["routes"][key]["records"]}
        for record in route["records"]:
            checked=actual[record["pv_id"]]
            if checked["lines"]!=record["lines"]:raise ValueError("实际生产几何与旁路行数不一致。")
            record.update(display_timed=checked["display_timed"],visual_patches=checked["visual_patches"],visual_rows=checked["visual_rows"],capacity_fallback=record["timed"]-checked["display_timed"])
    if (routes["A口型"]["timed"],routes["B音频"]["timed"],routes["MiliKara"]["timed"])!=(2533,expected_b_timed,119):
        raise ValueError("实际路线覆盖与本轮明确预期不同，停止发布覆盖表。")
    result.update(routes=routes,visual_postprocess=visual,visual_report=str((root/"visual-coverage.md").resolve()),generated_batch=str(root.resolve()),delivery_state=state)
    save(batch/"coverage.json",result)
    text=["# 独立路线覆盖与本轮自有视觉后处理","","原始可表示、实际逐字显示和视觉修整分列，路线不相加。声音精度未新增确认。MiliKara仅保留既有数据，本轮算法不依赖或修改它。","",
          "|路线|曲数|可表示/总行|实际逐字显示|容量回退|视觉修整片段/行|","|---|---:|---:|---:|---:|---|"]
    text.insert(2, "本表状态：" + state + "。B缓存：`" + str(caches["B音频"]) + "`。")
    for name,route in routes.items():
        text.append(f"|{name}|{route['songs']}|{route['timed']}/{route['lines']}|{sum(r['display_timed'] for r in route['records'])}|{sum(r['capacity_fallback'] for r in route['records'])}|{sum(r['visual_patches'] for r in route['records'])}/{sum(len(r['visual_rows']) for r in route['records'])}|")
    text += ["",f"本轮片段选择、拒绝、偏移及性能明细：`{root.resolve()/'visual-coverage.md'}`。正常片段保持；局部开关关闭回到原显示。","",
             "|路线|PVID|曲名|可表示/总行|实际逐字显示|视觉修整行号|可用句号|","|---|---:|---|---:|---:|---|---|"]
    with (batch/"coverage.csv").open("w",encoding="utf-8-sig",newline="") as stream:
        writer=csv.writer(stream);writer.writerow(["路线","曲号","曲名","总行","可表示行","实际逐字显示","容量回退","视觉片段","视觉修整行号","原可用句号","声学精度确认","SHA256"])
        for name,route in routes.items():
            for r in route["records"]:
                title=titles.get(r["pv_id"],"");visual_rows=",".join(map(str,r["visual_rows"]));timed_rows=",".join(map(str,r["timed_rows"]))
                text.append(f"|{name}|{r['pv_id']}|{title.replace('|','／')}|{r['timed']}/{r['lines']}|{r['display_timed']}|{visual_rows}|{timed_rows}|")
                writer.writerow([name,r["pv_id"],title,r["lines"],r["timed"],r["display_timed"],r["capacity_fallback"],r["visual_patches"],visual_rows,timed_rows,0,r["source_sha256"]])
    (batch/"coverage.md").write_text("\n".join(text)+"\n",encoding="utf-8")
    history=fixed/"history"/("before-visual-"+time.strftime("%Y%m%d-%H%M%S"));history.mkdir(parents=True,exist_ok=False)
    for suffix in ["md","json","csv"]:
        shutil.copy2(fixed/("coverage."+suffix),history/("coverage."+suffix));shutil.copy2(batch/("coverage."+suffix),fixed/("coverage."+suffix))
    print("固定覆盖表已从本轮实际缓存重生；三路线分列，声音精度仍待验收。")
    return result


if __name__=="__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser=ChineseParser(description="同步实际缓存的固定覆盖表及视觉修整统计。",add_help=False,usage="%(prog)s [选项]")
    parser._optionals.title="选项";parser.add_argument("-h","--help",action="help",help="显示帮助")
    # 输出根目录参数：读取本轮实际视觉审计，生成覆盖并保留被替换报告的历史。
    parser.add_argument("--output-dir",type=Path,default=ROOT/"artifacts/visual-wipe-20261027",help="本轮真实视觉审计和覆盖输出目录")
    # B缓存参数：统计本轮实际验证的候选，不能默默沿用历史缓存。
    parser.add_argument("--b-cache",type=Path,help="本轮实际方案B缓存目录")
    # 交付状态参数：明确候选与已部署，避免覆盖率表混淆版本。
    parser.add_argument("--state",default="部署基线",help="本轮候选或部署状态说明")
    # 本轮预期行数参数：主动拒绝无证据候选时必须明确给出新数量，不能绕过数量验证。
    parser.add_argument("--expected-b-timed",type=int,default=8567,help="本轮已经验证的B候选行数")
    args=parser.parse_args()
    summarize(args.output_dir.resolve(),args.b_cache,args.state,args.expected_b_timed)
