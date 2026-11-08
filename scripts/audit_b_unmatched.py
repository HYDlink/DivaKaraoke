#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""以实际安装文件生成B未完全覆盖清单，分开统计未对齐与显示容量回退。"""
import csv
import json
from pathlib import Path
import re
import shutil
import sys
from collections import Counter

from align_singing_benchmark import ChineseParser, digest, save
from audit_timing_patterns import read_timing
from run_audio_plan_b import ROOT


def snapshot(mod: Path, output: Path) -> dict:
    """只读安装目录，冻结当前309首实际文件及哈希，禁止用历史表代替现场。"""
    cache = output / "installed-cache"
    cache.mkdir(parents=True, exist_ok=True)
    records = []
    for path in sorted((mod / "lyrics").glob("PV*.timing.audio.tsv")):
        prefix = path.name.removesuffix(".timing.audio.tsv")
        copied = []
        for suffix in (".srt", ".ruby.tsv", ".singers.tsv", ".ruby.audit.json"):
            p = path.parent / (prefix + suffix)
            if p.exists():
                shutil.copy2(p, cache / p.name)
                copied.append({"file":p.name,"sha256":digest(p)})
        target = cache / (prefix + ".timing.tsv")
        shutil.copy2(path, target)
        records.append({"pv_id":int(prefix[2:]),"timing_sha256":digest(path),"bindings":copied})
    result = {"state":"实际安装B快照，仅只读复制","mod":str(mod),"songs":len(records),"records":records}
    save(output / "installed-manifest.json", result)
    print(f"实际安装快照已冻结：{len(records)}首，未修改游戏文件。")
    return result


def summarize(output: Path, source: Path, display: Path, cache: Path | None = None) -> dict:
    """逐行分类拒绝原因并列出所有非全行字/词显示曲目，英文与外来语分列。"""
    display_rows = {}
    with display.open(encoding="utf-8-sig") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            display_rows[int(row["曲号"]),int(row["行号"])] = row
    titles = {}
    coverage = json.loads((ROOT / "artifacts/v3-library/coverage.json").read_text(encoding="utf-8"))
    for row in coverage.get("records",[]):
        titles[int(row["pv_id"])] = row.get("title","")
    cache = cache or output / "installed-cache"
    attempts = {}
    for stage in ("repair", "repair-partial", "context-windows", "context-partial"):
        selection = cache.parent.parent / stage / "selection.json"
        if selection.exists():
            for record in json.loads(selection.read_text(encoding="utf-8")).get("rejected", []):
                attempts[record["pv_id"], record["line"]] = record["reason"]
    songs, issues, totals = [], [], Counter()
    for path in sorted(cache.glob("PV*.timing.tsv")):
        pv = int(path.name[2:path.name.index(".")])
        mpath = source / "songs" / f"PV{pv:03d}" / "input-manifest.json"
        manifest = json.loads(mpath.read_text(encoding="utf-8")) if mpath.exists() else {}
        unresolved = {r["line"]:r["reason"] for r in manifest.get("unresolved_rows",[])}
        audit_path = cache / f"PV{pv:03d}.audio.audit.json"
        if not audit_path.exists():
            audit_path = ROOT / f"artifacts/repeated-onset-20261028/game-preview/cache/PV{pv:03d}.audio.audit.json"
        old = json.loads(audit_path.read_text(encoding="utf-8")) if audit_path.exists() else {}
        reasons = {r["line"]:r["reason"] for r in old.get("lines",[])}
        readings_path = cache / f"PV{pv:03d}.ruby.audit.json"
        readings = json.loads(readings_path.read_text(encoding="utf-8")) if readings_path.exists() else {}
        readings = {r["runtime_index"]:r for r in readings.get("rows",[]) if r.get("runtime_index")}
        rows = read_timing(path)
        missing, limited, grouped = [], [], []
        for row in rows:
            n = row["line"]
            actual = display_rows[pv,n]
            if any(s["length"]>1 for s in row["spans"]):
                grouped.append(n)
            if int(actual["显示逐字"]):
                continue
            latin = bool(re.search(r"[A-Za-z]",row["text"]))
            reading = readings.get(n,{})
            loan = any(s.get("kind")=="katakana" and re.search(r"[A-Za-z]",c.get("source_fragment",""))
                       for s in reading.get("alignment",{}).get("segments",[]) for c in s.get("candidates",[]))
            if row["mode"]=="timed":
                limited.append(n);category="显示窗口容量不足";reason="有B原始时间，但生产显示约束后只能整句推进。"
            else:
                missing.append(n)
                current_reason = reasons.get(n, "")
                reason = current_reason if "重复" in current_reason or "首轮" in current_reason else attempts.get((pv,n), unresolved.get(n,current_reason or "没有可用B行候选，需复核原始结果。"))
                if "重复" in reason or "首轮" in reason:
                    category="重复或声道证据主动回退"
                elif "留边" in reason or "敏感" in reason or "裁剪不稳定" in reason:
                    category="双留边声学路径不稳定"
                elif "评分" in reason or "边界" in reason or "弱" in reason:
                    category="声学评分或词边界证据不足"
                elif "消费" in reason or "发音单元" in reason:
                    category="发音消费失败：外来语/英文/音节"
                elif "读音" in reason:
                    category="完整读音来源未解"
                elif "旧SRT" in reason or "不符" in reason:
                    category="正文或注音绑定失配"
                else:
                    category="声学或导出合同失败"
            totals[category]+=1
            totals["正文含英文字母的回退行" if latin else "正文不含英文字母的回退行"]+=1
            issues.append({"pv_id":pv,"title":titles.get(pv,""),"line":n,"text":row["text"],"category":category,"reason":reason,
                           "latin_in_text":latin,"katakana_roman_source":loan,"reading_status":reading.get("alignment",{}).get("status","未知")})
        songs.append({"pv_id":pv,"title":titles.get(pv,""),"lines":len(rows),"display_timed":len(rows)-len(missing)-len(limited),
                      "unmatched":missing,"capacity_fallback":limited,"grouped_rows":grouped,"source_sha256":digest(path)})
    result={"state":"指定缓存生产显示的未完全覆盖清单；有字/词时间不等于逐字声学精度确认", "cache":str(cache),"songs":len(songs),"lines":sum(r["lines"] for r in songs),
            "incomplete_songs":sum(bool(r["unmatched"] or r["capacity_fallback"]) for r in songs),"counts":dict(totals),"records":songs,"issues":issues}
    save(output/"unmatched.json",result)
    with (output/"unmatched-lines.csv").open("w",encoding="utf-8-sig",newline="") as stream:
        writer=csv.writer(stream);writer.writerow(["曲号","曲名","行号","正文","分类","原因","正文含英文","片假名来源含罗马字"])
        for r in issues:writer.writerow([r[k] for k in ("pv_id","title","line","text","category","reason","latin_in_text","katakana_roman_source")])
    text=["# 方案B所有未完全覆盖PV","",result["state"],"",f"缓存：`{cache}`。","",f"{len(songs)}首中{result['incomplete_songs']}首至少有一行整句回退；单独列出未匹配与显示容量回退。词组内部不声称每个汉字有独立声学边界。","", "|原因|行数|","|---|---:|"]
    text += [f"|{k}|{v}|" for k,v in totals.items()]
    text += ["","|PVID|曲名|实际字/词显示行/总行|未匹配句号|显示容量回退句号|","|---|---|---:|---|---|"]
    text += [f"|{r['pv_id']}|{r['title'].replace('|','／')}|{r['display_timed']}/{r['lines']}|{','.join(map(str,r['unmatched'])) or '—'}|{','.join(map(str,r['capacity_fallback'])) or '—'}|" for r in songs if r["unmatched"] or r["capacity_fallback"]]
    (output/"unmatched-pvs.md").write_text("\n".join(text)+"\n",encoding="utf-8")
    print(f"全库清单完成：{len(songs)}首，{result['incomplete_songs']}首未全部覆盖，{len(issues)}行整句回退。")
    return result


def main() -> None:
    """生成实际安装快照，或读取生产显示审计生成分类清单。"""
    sys.stdout.reconfigure(encoding="utf-8")
    parser=ChineseParser(description="方案B实际安装未匹配全库清单。")
    # 安装Mod参数：只读，绝不替换现场文件。
    parser.add_argument("--mod-dir",type=Path,default=Path("E:/SteamLibrary/steamapps/common/Hatsune Miku Project DIVA Mega Mix Plus/mods/MMFreeLyrics"),help="实际安装Mod目录")
    # 原声学目录参数：提取原始拒绝理由。
    parser.add_argument("--audio-dir",type=Path,default=ROOT/"artifacts/audio-plan-b",help="原始B输入与结果目录")
    # 输出结果目录参数：冻结现场并保存完整PV/逐行分类报告。
    parser.add_argument("--output-dir",type=Path,default=ROOT/"artifacts/b-unmatched-20261101",help="快照和报告目录")
    # 显示审计参数：传入后生成报告；未传入时只冻结现场。
    parser.add_argument("--display-audit",type=Path,help="生产C++逐行显示审计TSV")
    # 候选缓存参数：报告读取本轮生产验证缓存，省略时使用实际安装快照。
    parser.add_argument("--cache-dir",type=Path,help="已生产验证的指定缓存")
    args=parser.parse_args()
    if args.display_audit:summarize(args.output_dir,args.audio_dir,args.display_audit,args.cache_dir)
    else:snapshot(args.mod_dir,args.output_dir)


if __name__=="__main__":
    main()
