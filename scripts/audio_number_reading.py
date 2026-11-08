#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""为内部声学对齐生成有界数字读法候选，绝不增加画面注音。"""
import re
import unicodedata
from itertools import product
from furigana_alignment import number_readings


def candidates(text: str) -> list[str]:
    """保留数值读法和逐位读法供声音比较，过长或不明格式拒绝猜测。"""
    plain = unicodedata.normalize("NFKC", text)
    if not re.fullmatch(r"[0-9]{1,4}(?:\.[0-9]{1,3})?", plain):
        raise ValueError("数字格式或长度超出已验证候选范围。")
    digits = {"0": ("zero", "rei"), "1": ("ichi",), "2": ("ni",), "3": ("san",),
              "4": ("yon", "shi"), "5": ("go",), "6": ("roku",), "7": ("nana", "shichi"), "8": ("hachi",), "9": ("kyuu", "ku")}
    whole, dot, fraction = plain.partition(".")
    cardinal = sorted(number_readings(int(whole))) if len(whole) == 1 or not whole.startswith("0") else []
    spelled = ["".join(x) for x in product(*(digits[c] for c in whole))]
    prefixes = list(dict.fromkeys(cardinal + spelled))
    suffixes = ["ten" + "".join(x) for x in product(*(digits[c] for c in fraction))] if dot else [""]
    values = list(dict.fromkeys(left + right for left in prefixes for right in suffixes))
    if len(values) > 16:
        raise ValueError("数字读法候选过多，需额外可靠来源。")
    return values
