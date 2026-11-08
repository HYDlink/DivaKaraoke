#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B专用发音消费：连接正文已明示的假名，英文只声明整词候选，不改A口型规则。"""
import re

import build_character_timeline as source


def literal_kana_units(text: str, choice: dict) -> list[dict]:
    """按正文明确的日文假名生成声学输入，源英文范围整体保留，不伪造字母对应。"""
    text = source.reading.hira(text)
    chunks, cursor = [], 0
    while cursor < len(text):
        pair = text[cursor:cursor + 2]
        kana = pair if pair in source.reading.HIRA_ROMAN else text[cursor]
        chunks.append(kana); cursor += len(kana)
    roman = []
    for kana in chunks:
        if kana == "ん":roman.append("n")
        elif kana in {"っ", "ー"}:roman.append(kana)
        else:
            forms = source.reading.HIRA_ROMAN.get(kana, [])
            if not forms:raise ValueError("正文假名没有已支持的发音形式。")
            preferred={"し":"shi","ち":"chi","つ":"tsu","ふ":"fu","じ":"ji"}.get(kana)
            roman.append(preferred if preferred in forms else min(forms,key=lambda value:(len(value),forms.index(value))))
    for i, value in enumerate(roman):
        if value == "ー":
            if i == 0 or roman[i-1][-1:] not in "aeiou":raise ValueError("长音没有可证明的前置元音。")
            roman[i] = roman[i-1][-1]
        elif value == "っ":
            if i+1 == len(roman) or roman[i+1][:1] not in "bcdfghjklmpqrstvwxyz":raise ValueError("促音缺少明确后续辅音。")
            roman[i] = roman[i+1][0]
    result=[]
    for kana,value in zip(chunks,roman):
        result.append({"kana":kana,"roman":value,"vowel":value[-1].replace("u","o") if value[-1] in "aeiou" else None,
                       "source_start":choice["source_start"],"source_end":choice["source_end"],
                       "source_range_basis":"整段来源范围，不声明英文字母到假名边界", "reading_basis":"正文已明确的日文假名"})
    return result


def build(reading: dict, number_choices: dict[int, str] | None = None) -> dict:
    """完整消费唯一来源段落，分开保存原始罗马字、声学读法及英文整词粒度。"""
    if reading.get("alignment",{}).get("status") != "aligned":
        from recover_audio_katakana import recover
        reading=recover(reading)
    units, segments, targets, changes, numbers = [], [], [], [], []
    previous = 0
    for segment in reading["alignment"]["segments"]:
        choices = {(c["source_start"],c["source_end"],c["source_fragment"]):c for c in segment["candidates"]}
        if len(choices)!=1:raise ValueError("正文与来源消费范围不唯一。")
        choice=next(iter(choices.values()));fragment=choice["source_fragment"]
        if choice["source_start"] != previous or choice["source_end"]-choice["source_start"] != len(fragment):
            raise ValueError("来源消费范围不连续或长度不符。")
        previous=choice["source_end"]
        parts=[];basis="来源罗马音"
        if fragment:
            if segment["kind"] == "number" and fragment.isdigit():
                from audio_number_reading import candidates
                import unicodedata
                if fragment != unicodedata.normalize("NFKC", segment["text"]).replace(".", ""):
                    raise ValueError("裸数字来源与正文数值不符，禁止改读法掩盖失配。")
                alternatives = candidates(segment["text"])
                chosen = (number_choices or {}).get(segment["start"], alternatives[0])
                if chosen not in alternatives:
                    raise ValueError("指定数字读法不在完整候选集合中。")
                parts = source.parse_units(chosen, 0)
                for part in parts:
                    part.update(source_start=choice["source_start"], source_end=choice["source_end"], source_range_basis="整段数字来源范围，不声明单个数字对应发音")
                numbers.append({"start":segment["start"],"text":segment["text"],"alternatives":alternatives,"selected":chosen})
                basis="数字内部读法候选，需声学复核；画面不新增注音"
            elif segment["kind"] == "latin" and re.fullmatch("[a-z']+",fragment):
                parts=[{"roman":fragment,"kana":segment["text"],"vowel":None,"source_start":choice["source_start"],"source_end":choice["source_end"],"reading_basis":"英文拼写仅作整词模型候选"}]
                basis="英文整词候选，不声明逐字母发音"
            else:
                try:parts=source.parse_units(fragment,choice["source_start"])
                except ValueError:
                    if segment["kind"] not in {"kana","katakana"}:raise
                    parts=literal_kana_units(segment["text"],choice);basis="正文明示假名替代来源英文拼写"
                if segment["kind"]=="katakana" and not re.fullmatch(source.reading.kana_pattern(segment["text"],set(),0),fragment):
                    parts=literal_kana_units(segment["text"],choice);basis="正文明示假名替代来源英文拼写"
        target="".join(u["roman"] for u in parts)
        targets.append(target)
        if target!=fragment or basis.startswith("英文"):
            changes.append({"text":segment["text"],"source_fragment":fragment,"acoustic_target":target,"basis":basis,"source_start":choice["source_start"],"source_end":choice["source_end"]})
        segments.append({"text":segment["text"],"start":segment["start"],"length":segment["length"],"kind":segment["kind"],"first_unit":len(units),"last_unit":len(units)+len(parts),"reading_basis":basis})
        units.extend(parts)
    expected="".join(re.findall("[a-z0-9']+",reading["romaji"].lower()))
    if previous!=len(expected) or not units:
        raise ValueError("来源读音未完整消费。")
    target=" ".join(t for t in targets if t) if changes else reading["romaji"]
    if "".join(re.findall("[a-z']+",target.lower()))!="".join(u["roman"] for u in units):
        raise ValueError("声学输入与发音单元不一致。")
    recovery=reading.get("reading_recovery")
    if recovery:
        for unit in units:unit["source_range_basis"]="声学规范读法内偏移；原始来源范围见reading_recovery"
        changes+=recovery["changes"]
    return {"romaji":target,"source_romaji":reading.get("source_romaji_original",reading["romaji"]),"reading_units":units,"reading_segments":segments,
            "reading_normalization":changes,"reading_recovery":recovery,"ruby_spans":reading["spans"],"number_candidates":numbers}
