# -*- coding: utf-8 -*-
"""定义第三版时间旁路的UTF-8、UTF-16索引及整数毫秒合同。"""
from __future__ import annotations

import hashlib
from pathlib import Path

# 合同允许不计时的无声装饰；普通汉字/假名/数字不得通过此表绕过覆盖检查。
DECORATIONS = set(" \t\n\r　、。！？!?…‥・･「」『』（）()［］[]\"“”‘’,.，：:;；〜～―♪♫♬♡♥☆★")


def checksum(path: Path) -> str:
    """计算绑定文件的SHA-256，不对换行或正文做隐式规范化。"""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def utf16_length(text: str) -> int:
    """显式转换为Windows使用的UTF-16码元长度。"""
    return len(text.encode("utf-16-le")) // 2


def escape(text: str) -> str:
    """转义TSV文本字段，保留原始反斜杠、制表和换行。"""
    return text.replace("\\", "\\\\").replace("\t", "\\t").replace("\r", "\\r").replace("\n", "\\n")


def unescape(text: str) -> str:
    """严格恢复TSV文本，拒绝未定义转义及末尾孤立反斜杠。"""
    result, index = [], 0
    while index < len(text):
        if text[index] != "\\":
            result.append(text[index])
        else:
            index += 1
            if index >= len(text) or text[index] not in "\\trn":
                raise ValueError("时间旁路含未知文本转义。")
            result.append({"\\": "\\", "t": "\t", "r": "\r", "n": "\n"}[text[index]])
        index += 1
    return "".join(result)


def milliseconds(raw_time: int) -> int:
    """将非负DSC原始整数最后一次四舍五入为绝对毫秒，避免累计漂移。"""
    if raw_time < 0:
        raise ValueError("不接收负的歌曲时刻。")
    return (raw_time + 50) // 100


def serialize(document: dict) -> str:
    """按文档指定的v1/v2/v3写入完整行合同及正文/Ruby绝对时间，不改行显示时间。"""
    records = [["META", document["schema_version"], document["pv_id"], len(document["lines"]), "ms", "utf16",
                document["srt_sha256"], document["ruby_sha256"]]]
    for row in document["lines"]:
        number = row["line"]
        records.append(["LINE", number, row["start_ms"], row["end_ms"], row["mode"], escape(row["text"])])
        for span_id, span in enumerate(row["spans"], 1):
            records.append(["SPAN", number, span_id, span["start"], span["length"], escape(span["reading"]), span["granularity"]])
            for step_id, step in enumerate(span["steps"], 1):
                records.append(["STEP", number, span_id, step_id, step["start_ms"], step["end_ms"],
                                step["from"], step["to"], step["denominator"], step["basis"]])
        for ruby in row["rubies"]:
            records.append(["RUBY", number, ruby["span"], ruby["start"], ruby["length"],
                            ruby["start_ms"], ruby["end_ms"], ruby["basis"]])
    return "\n".join("\t".join(map(str, record)) for record in records) + "\n"


def alignment_evidence(expected: str, actual: str | tuple[str, ...]) -> dict:
    """保留最小编辑距离下所有可能匹配位置，不用单条贪心路径伪造确定切点。"""
    n, m = len(expected), len(actual)
    forward = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        forward[i][0] = i
    for j in range(m + 1):
        forward[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            forward[i][j] = min(forward[i - 1][j] + 1, forward[i][j - 1] + 1,
                                forward[i - 1][j - 1] + (expected[i - 1] not in actual[j - 1]))
    backward = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n, -1, -1):
        backward[i][m] = n - i
    for j in range(m, -1, -1):
        backward[n][j] = m - j
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            backward[i][j] = min(backward[i + 1][j] + 1, backward[i][j + 1] + 1,
                                 backward[i + 1][j + 1] + (expected[i] not in actual[j]))
    cost = forward[n][m]
    possibilities = []
    for i, vowel in enumerate(expected):
        matches = [j for j in range(m) if vowel in actual[j]
                   and forward[i][j] + backward[i + 1][j + 1] == cost]
        deleted = any(forward[i][j] + 1 + backward[i + 1][j] == cost for j in range(m + 1))
        substituted = any(vowel not in actual[j] and forward[i][j] + 1 + backward[i + 1][j + 1] == cost
                          for j in range(m))
        possibilities.append({"vowel_index": i, "matching_event_positions": matches,
                              "may_be_deleted": deleted, "may_be_substituted": substituted,
                              "unique_under_this_model": len(matches) == 1 and not deleted and not substituted})
    return {"edit_distance": cost, "vowel_candidates": possibilities}
