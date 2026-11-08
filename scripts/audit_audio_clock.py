#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""复用现有DSC读取器核对OGG零点到PV时钟的映射，不解包或实现新解析器。"""
import hashlib
import json
from pathlib import Path
import sys

from align_singing_benchmark import ChineseParser, save
from build_singer_timeline import read_commands

ROOT=Path(__file__).resolve().parents[1]


def audio_clock(timeline: dict) -> dict:
    """仅接纳完整DSC中唯一的MUSIC_PLAY时刻，多播放或未知来源明确拒绝猜测。"""
    path=Path(timeline["source"]["dsc"]);database=Path(timeline["source"]["opcode_db"])
    commands,_,_=read_commands(path,database)
    events=[{k:r[k] for k in ["index","offset","raw_time","params","branch"]} for r in commands if r["name"]=="MUSIC_PLAY"]
    times={r["raw_time"] for r in events}
    result={"pv_id":timeline["pv_id"],"dsc":str(path),"dsc_sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"events":events}
    if len(times)!=1 or None in times or any(r["params"] for r in events):
        result.update(status="音乐时钟有歧义，不能猜偏移",offset_ms=None)
    else:
        raw=next(iter(times));result.update(status="唯一播放起点已核对",raw_start=raw,offset_ms=raw/100.0)
    return result


def run(cache: Path, output: Path) -> dict:
    """从当前309首成功缓存核查所有已知播放起点，保留失败与非零名单。"""
    entries=json.loads((cache/"export-manifest.json").read_text(encoding="utf-8"))["entries"]
    records=[]
    for entry in entries:
        pv=int(entry["pv_id"])
        try:records.append(audio_clock(json.loads((cache/f"PV{pv:03d}.json").read_text(encoding="utf-8"))))
        except (OSError,ValueError,KeyError) as error:records.append({"pv_id":pv,"status":"来源未能完整核对","reason":str(error),"offset_ms":None})
    result={"status":"实际DSC音乐起点审计完成","records":records,"nonzero":[r["pv_id"] for r in records if r["offset_ms"]],"ambiguous":[r["pv_id"] for r in records if r["offset_ms"] is None]}
    save(output,result);print(f"音乐时钟审计：{len(records)}首，非零起点{len(result['nonzero'])}首，未知/歧义{len(result['ambiguous'])}首。")
    return result


if __name__=="__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser=ChineseParser(description="核对原音频与PV时钟。",add_help=False,usage="%(prog)s [选项]")
    parser._optionals.title="选项";parser.add_argument("-h","--help",action="help",help="显示帮助")
    # 缓存参数：复用已有DSC来源和生产解码器，不能用外部猜测时间。
    parser.add_argument("--cache-dir",type=Path,default=ROOT/"artifacts/v3-iteration-3/export/cache",help="当前成功歌词缓存")
    # 输出结果文件参数：保存每首原始播放命令及其时钟映射，保留歧义原因。
    parser.add_argument("--output",type=Path,default=ROOT/"artifacts/audio-clock-20261028/audit.json",help="音乐时钟审计JSON结果文件")
    args=parser.parse_args();run(args.cache_dir,args.output)
