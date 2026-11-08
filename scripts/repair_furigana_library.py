#!/usr/bin/env python3
"""在独立快照修复全量缺标，并安全重绑未改变的既有逐字时间。"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
import shutil
import sys
from collections import Counter
from pathlib import Path

from export_lyrics import manifest_files
from furigana_recovery import merge_confirmed_spans
from generate_furigana_sidecar import KANJI_PATTERN, generate_line_ruby


def digest(path: Path) -> str:
    """计算原始文件哈希，不隐式改变换行和编码。"""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path: Path) -> dict:
    """读取已有UTF-8文档，兼容历史BOM。"""
    return json.loads(path.read_text(encoding='utf-8-sig'))


def write_json(path: Path, value: dict) -> None:
    """保存中文可读审计，不改变旧回归基线文件。"""
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def ruby_records(rows: list) -> str:
    """严格按已有有效行号序列化旁路，保留空注音行。"""
    lines = ['# MMFreeLyrics Ruby TSV v1：有效行号<TAB>起点:长度:平假名；...']
    for row in rows:
        if row.get('runtime_index') is not None:
            lines.append(str(row['runtime_index'])+'\t'+';'.join(f"{s['start']}:{s['length']}:{s['ruby']}" for s in row['spans']))
    return '\n'.join(lines)+'\n'


def check_spans(row: dict) -> list[int]:
    """核对跨度、重复覆盖和读音字符，返回实际尚未覆盖的汉字。"""
    text = row['japanese'];covered = set()
    for span in row['spans']:
        a,b = span['start'],span['start']+span['length']
        if not 0<=a<b<=len(text) or not re.fullmatch('[ぁ-ゖー]+',span['ruby']):
            raise ValueError(f"注音跨度或字符无效：{text}")
        positions = set(range(a,b))
        if covered&positions:raise ValueError(f"注音跨度重叠：{text}")
        covered |= positions
    return [i for i,c in enumerate(text) if KANJI_PATTERN.fullmatch(c) and i not in covered]


def rebind_timing(cache: Path, baseline: Path, prefix: str, old_rows: list, new_rows: list) -> int:
    """仅在所有已计时行注音原样保持时重绑全文件哈希，不重算任何时间或口型。"""
    target = cache/(prefix+'.timing.tsv')
    if not target.is_file():return 0
    original = (baseline/target.name).read_text(encoding='utf-8')
    lines = original.splitlines();meta = lines[0].split('\t')
    if meta[0]!='META' or meta[7]!=digest(baseline/(prefix+'.ruby.tsv')):
        raise ValueError(f'{prefix} 旧时间文件与旧注音没有正确绑定。')
    timed = [int(parts[1]) for line in lines[1:] if (parts:=line.split('\t'))[0]=='LINE' and parts[4]=='timed']
    old = {r['runtime_index']:r for r in old_rows if r.get('runtime_index') is not None}
    new = {r['runtime_index']:r for r in new_rows if r.get('runtime_index') is not None}
    for number in timed:
        if old[number]['spans']!=new[number]['spans']:
            raise ValueError(f'{prefix} 第{number}行已有逐字计时，注音变化不能仅重绑哈希。')
    new_hash = digest(cache/(prefix+'.ruby.tsv'))
    meta[7] = new_hash;lines[0] = '\t'.join(meta)
    target.write_text('\n'.join(lines)+'\n',encoding='utf-8')
    # 除META绑定外，整份生产时间旁路必须逐字节相同。
    if target.read_text(encoding='utf-8').splitlines()[1:]!=original.splitlines()[1:]:
        raise ValueError(f'{prefix} 时间数据发生了意外改变。')
    audit_path = cache/(prefix+'.timing.audit.json');audit = read_json(audit_path)
    audit['ruby_coverage_rebind'] = {
        'policy':'只重绑注音；所有原计时行、正文时间、Ruby时间、口型判断保持原结果',
        'verified_timed_rows':timed,'previous_timing_sha256':digest(baseline/target.name),
        'previous_ruby_sha256':digest(baseline/(prefix+'.ruby.tsv')),
        'new_ruby_sha256':new_hash,'previous_reading_audit':copy.deepcopy(audit['inputs']['reading_audit']),
        'note':'原生成器及口型指纹为历史生成证据；本轮没有尝试增加逐字覆盖。'}
    for key,suffix in [('ruby','.ruby.tsv'),('reading_audit','.ruby.audit.json')]:
        path = cache/(prefix+suffix);audit['inputs'][key] = {'path':str(path.resolve()),'sha256':digest(path)}
    write_json(audit_path,audit)
    return len(timed)


def repair(baseline: Path, output: Path, reuse_candidate: bool = False) -> dict:
    """逐行处理所有缺标、保留既有正确跨度，生成完整可安装快照及逐项差异。"""
    manifest = read_json(baseline/'export-manifest.json')
    for item in manifest_files(manifest,True):
        if digest(baseline/item['file'])!=item['sha256']:raise ValueError('输入基线哈希不符：'+item['file'])
    cache = output/'export/cache'
    if cache.exists() and not reuse_candidate:raise ValueError('输出快照已存在，请使用新目录或显式重算未部署候选。')
    if cache.resolve()==baseline.resolve():raise ValueError('禁止覆盖输入回归基线。')
    cache.parent.mkdir(parents=True,exist_ok=True)
    if not cache.exists():shutil.copytree(baseline,cache)
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools/furigana_runtime'))
    from janome.tokenizer import Tokenizer
    tokenizer = Tokenizer();counts = Counter();changes = [];pending = [];reference_rows = [];timed_total = 0
    for entry in manifest['entries']:
        prefix = f"PV{entry['pv_id']:03d}";path = cache/(prefix+'.ruby.audit.json');audit = read_json(baseline/path.name)
        old_rows = copy.deepcopy(audit['rows'])
        for row in audit['rows']:
            before = check_spans(row)
            if not before:continue
            counts['原缺标行']+=1
            counts['原整句零注音']+=not bool(row['spans'])
            old_spans = copy.deepcopy(row['spans'])
            recovered = copy.deepcopy(generate_line_ruby(tokenizer,row['japanese'],row.get('romaji','')))
            # 已确认的跨度保持；局部新结果不得覆盖已有正确注音。
            recovered['spans'] = merge_confirmed_spans(old_spans,recovered['spans'])
            additions = [s for s in recovered['spans'] if s not in old_spans]
            recovered['alignment']['spans'] = recovered['spans']
            row.update(copy.deepcopy(recovered));after = check_spans(row);row['uncovered_kanji_positions'] = after
            row['review_reasons'] = [r for r in row['review_reasons'] if not r.startswith('存在未确认读音的汉字')]
            if after:row['review_reasons'].append('存在未确认读音的汉字，位置：'+','.join(map(str,after)))
            if recovered['alignment'].get('reference_spans'):
                counts['含词典阅读参考行']+=1
                reference_rows.append({'pv_id':entry['pv_id'],'line':row['runtime_index'],'text':row['japanese'],
                                       'romaji':row['romaji'],'references':recovered['alignment']['reference_spans']})
            if additions:
                counts['获恢复行']+=1;counts['完整恢复行']+=not bool(after)
                changes.append({'pv_id':entry['pv_id'],'line':row['runtime_index'],'text':row['japanese'],
                                'romaji':row['romaji'],'before':old_spans,'after':row['spans'],'remaining':after})
            if after:
                non_sung = all(any(m.start()<=i<m.end() for m in re.finditer(r'[（(]笑[）)]',row['japanese'])) for i in after) and '(lol)' in row['romaji'].lower()
                reason = '非演唱旁注（笑）' if non_sung else '来源与正文差异或读音仍需复核'
                counts['仍有缺标行']+=1;counts['其中非演唱旁注']+=non_sung
                counts['剩余整句零注音']+=not bool(row['spans'])
                pending.append({'pv_id':entry['pv_id'],'line':row['runtime_index'],'text':row['japanese'],
                                'romaji':row['romaji'],'missing':''.join(row['japanese'][i] for i in after),
                                'positions':after,'reason':reason,'spans':row['spans']})
        audit['algorithm'] = '来源整句与局部词锚 v3；已完整覆盖的旧行原样保留'
        write_json(path,audit);(cache/(prefix+'.ruby.tsv')).write_text(ruby_records(audit['rows']),encoding='utf-8')
        timed_total += rebind_timing(cache,baseline,prefix,old_rows,audit['rows'])
        for item in entry['files']:item['sha256'] = digest(cache/item['file'])
    manifest['ruby_repair'] = {'baseline':str(baseline.resolve()),'summary':dict(counts),'timed_rows_preserved':timed_total,
                                'method':'所有缺标行检查；保留已确认跨度；部分恢复不冒充整句消费完整来源'}
    generated = [read_json(cache/f"PV{e['pv_id']:03d}.ruby.audit.json") for e in manifest['entries']]
    all_rows = [row for document in generated for row in document['rows']]
    manifest['ruby_generation'] = {'songs':len(manifest['entries']),'spans':sum(len(r['spans']) for r in all_rows),
        'rows_requiring_review':sum(bool(r['review_reasons']) for r in all_rows),
        'uncovered_kanji_rows':sum(bool(r['uncovered_kanji_positions']) for r in all_rows),
        'uncovered_kanji_characters':sum(len(r['uncovered_kanji_positions']) for r in all_rows)}
    write_json(cache/'export-manifest.json',manifest)
    report = {'songs':len(manifest['entries']),'summary':dict(counts),'timed_rows_preserved':timed_total,
              'cache':str(cache.resolve()),'changes':changes,'pending':pending,'reading_references':reference_rows}
    write_json(output/'repair-report.json',report)
    notes = ['# 缺注音修复与剩余差异','',f"{len(manifest['entries'])}首；统计：{dict(counts)}；保留原逐字行{timed_total}。",'',
             '本轮只补注音，不增加逐字覆盖；已确认旧跨度保持。未确认来源不强塞词典读音。','',
             '| PV | 有效行 | 未确认字 | 原句 | 来源唱法 | 分类 |','|---|---:|---|---|---|---|']
    for r in pending:
        fields = [str(r['pv_id']),str(r['line']),r['missing'],r['text'],r['romaji'],r['reason']]
        notes.append('| '+' | '.join(f.replace('|','／').replace('\n',' ') for f in fields)+' |')
    (output/'unresolved.md').write_text('\n'.join(notes)+'\n',encoding='utf-8')
    print(f"缺标修复完成：{len(manifest['entries'])}首；{counts['获恢复行']}行获恢复，{counts['仍有缺标行']}行仍有差异；原{timed_total}个逐字行保持。")
    return report


def main() -> int:
    """解析只读基线与独立输出目录，异常用中文报告。"""
    sys.stdout.reconfigure(encoding='utf-8');sys.stderr.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description='修复来源确认的全量缺标并保持既有逐字时间')
    # 输入参数：只读使用已部署成功缓存，不覆盖原回归基线。
    parser.add_argument('--baseline-cache',type=Path,required=True,help='已有完整清单、时间线和旁路的只读基线目录')
    # 输出参数：保存新的成套缓存、差异审计和剩余问题表。
    parser.add_argument('--output-dir',type=Path,required=True,help='新的迭代输出目录，不覆盖已有快照')
    # 重算参数：仅复用当前尚未部署的工作候选；原输入和独立旧基线不变。
    parser.add_argument('--reuse-candidate',action='store_true',help='在同一未部署工作目录从原输入重新计算，不复制不变文件')
    args = parser.parse_args()
    try:repair(args.baseline_cache,args.output_dir,args.reuse_candidate)
    except (OSError,ValueError,KeyError) as error:
        print('修复中止：'+str(error),file=sys.stderr);return 1
    return 0


if __name__=='__main__':
    raise SystemExit(main())
