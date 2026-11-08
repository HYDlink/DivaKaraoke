#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只恢复可靠锚之间正文已明确的片假名，未知汉字及不明发音保持拒绝。"""
import copy
import re

import furigana_alignment as reading
from character_timing_format import DECORATIONS


def recover(row: dict) -> dict:
    """保留原始来源，只替换唯一片假名缺口，并重新证明整行消费与已有注音不变。"""
    from audio_reading_units import literal_kana_units
    alignment=row.get("alignment",{})
    text=row["japanese"]
    if any(ord(ch)>0xffff for ch in text):raise ValueError("部分读音含代理对位置，不能猜范围。")
    source="".join(re.findall("[a-z']+",row["romaji"].lower()))
    if alignment.get("status")=="unmatched":
        # 全文没有未知汉字时，只把唯一匹配到原始来源的固定平假名建立为锚。
        declared=reading.build_units(text,[],set())
        if not any(u.kind=="katakana" for u in declared) or any(u.kind not in {"kana","katakana"} and not all(ch in DECORATIONS for ch in u.text) for u in declared):
            raise ValueError("没有完整唯一来源读音，参考注音不当成演唱真值。")
        fixed=[]
        for unit in declared:
            if unit.kind!="kana":continue
            matches=list(re.finditer(unit.pattern,source))
            if len(matches)!=1:raise ValueError("固定平假名在原始来源中不是唯一锚。")
            match=matches[0]
            fixed.append({"start":unit.start,"length":unit.end-unit.start,"text":unit.text,"source_start":match.start(),"source_end":match.end()})
        alignment={"status":"partial","source_normalized":source,"anchors":fixed}
    if alignment.get("status")!="partial":raise ValueError("没有完整唯一来源读音，参考注音不当成演唱真值。")
    if source!=alignment.get("source_normalized"):raise ValueError("局部锚与原始来源规范化不一致。")
    anchors=sorted(alignment.get("anchors",[]),key=lambda a:(a["start"],a["source_start"]))
    anchors=anchors+[{"start":len(text),"length":0,"source_start":len(source),"source_end":len(source)}]
    previous_text=previous_source=0
    replacements=[]
    for anchor in anchors:
        start,end=anchor["start"],anchor["start"]+anchor["length"]
        first,last=anchor["source_start"],anchor["source_end"]
        if start<previous_text or first<previous_source or end>len(text) or last>len(source):
            raise ValueError("已有局部锚重叠或越界，不能恢复。")
        if anchor.get("text") and text[start:end]!=anchor["text"]:
            raise ValueError("已有局部锚正文不符，拒绝使用旧锚。")
        gap=text[previous_text:start];fragment=source[previous_source:first]
        if gap:
            if all(ch in DECORATIONS for ch in gap):
                if fragment:raise ValueError("无声装饰范围内还有未消费发音。")
            else:
                if not fragment:raise ValueError("正文缺口没有来源发音，不能补造。")
                pieces=[]
                for unit in reading.build_units(gap,[],set()):
                    if unit.kind=="katakana":
                        choice={"source_start":previous_source,"source_end":first}
                        pieces.extend(literal_kana_units(unit.text,choice))
                    elif not all(ch in DECORATIONS for ch in unit.text):
                        raise ValueError("未解范围含未知汉字、助词或其它发音，保持拒绝。")
                if not pieces:raise ValueError("缺口没有明确片假名发音。")
                replacements.append({"text":gap,"source_start":previous_source,"source_end":first,
                                     "source_fragment":fragment,"acoustic_target":"".join(u["roman"] for u in pieces),"basis":"唯一局部锚之间正文明示片假名"})
        elif fragment:raise ValueError("有来源发音没有对应正文。")
        previous_text=end;previous_source=last
    if not replacements:raise ValueError("局部读音没有可恢复的明确片假名缺口。")
    patched=source
    for r in reversed(replacements):patched=patched[:r["source_start"]]+r["acoustic_target"]+patched[r["source_end"]:]
    rebuilt=reading.align_lyric_reading(text,patched,row.get("dictionary_hints",[]),set())
    if rebuilt.get("status")!="aligned" or rebuilt.get("spans",[])!=row.get("spans",[]):
        raise ValueError("片假名恢复后整行仍非唯一，或会改变已有注音，拒绝采用。")
    result=copy.deepcopy(row)
    result.update(source_romaji_original=row["romaji"],romaji=patched,alignment=rebuilt,
                  reading_recovery={"source_normalized_original":source,"phonetic_target":patched,"changes":replacements,"preserved_anchors":alignment["anchors"]})
    return result
