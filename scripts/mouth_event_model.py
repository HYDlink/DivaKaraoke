# -*- coding: utf-8 -*-
"""识别动画内部的连续更新编码，保留真实重复起唱；不推断第五参数的引擎语义。"""
from collections import Counter, defaultdict


def mark_zero_boundaries(mouths: list[dict]) -> tuple[list[dict], dict | None]:
    """本曲至少十二次、三种姿态出现归零参数时生成边界备选，事件保留且不直接认定其声学身份。"""
    zeros = [e for e in mouths if e["branch"] == 0 and e["params"][2] not in {8, 28} and e["params"][4] == 0]
    types = sorted({e["params"][2] for e in zeros})
    if len(zeros) < 12 or len(types) < 3:
        return mouths, None
    indices = {e["index"] for e in zeros}
    output = [{**e, "_boundary_only_candidate": True} if e["index"] in indices else e for e in mouths]
    return output, {"zero_events": len(zeros), "animation_types": types,
                    "basis": "本曲跨姿态重复归零模式，只作事件边界备选；未知第五参数语义，不直接删除原事件"}


def isolated_episodes(track: list[dict], start_raw: int, end_raw: int) -> list[tuple[int, int]]:
    """只按中性姿态持续至少600ms的间隔产生连续片段；不凭事件类别宣称真实静音或剧情表情。"""
    boundaries, neutral = [start_raw], None
    for event in track:
        if not start_raw <= event["raw_time"] < end_raw:
            continue
        if event["params"][2] in {8, 28}:
            neutral = event["raw_time"]
        else:
            if neutral is not None and event["raw_time"] - neutral >= 60000:
                boundaries.append(event["raw_time"])
            neutral = None
    if len(boundaries) < 2:
        return []
    boundaries.append(end_raw)
    return list(zip(boundaries, boundaries[1:]))


def normalize_updates(mouths: list[dict]) -> tuple[list[dict], list[dict]]:
    """仅合并同槽同姿态的参数更新；策略由本曲跨多个姿态的一致模式产生，非按曲写规则。"""
    counts, changed, types, previous = Counter(), Counter(), defaultdict(set), {}
    for event in mouths:
        params = event["params"]
        key = (event["branch"], params[0], params[1])
        prior = previous.get(key)
        previous[key] = event
        if params[2] in {8, 28} or params[4] < 0:
            continue
        policy = (key, params[4])
        counts[policy] += 1
        types[policy].add(params[2])
        if prior and prior["params"][2] == params[2] and prior["params"][4] != params[4]:
            changed[policy] += 1
    accepted = {p for p, n in counts.items() if n >= 12 and len(types[p]) >= 3 and changed[p]/n >= .95}
    previous, output, merged = {}, [], defaultdict(list)
    for event in mouths:
        params = event["params"]
        key = (event["branch"], params[0], params[1])
        policy = (key, params[4])
        prior = previous.get(key)
        previous[key] = event
        if (policy in accepted and prior and prior["params"][2] == params[2]
                and prior["params"][4] != params[4] and 0 <= event["raw_time"]-prior["raw_time"] <= 60000):
            merged[policy].append({"index": event["index"], "prior_index": prior["index"], "raw_time": event["raw_time"]})
        else:
            output.append(event)
    evidence = [{"branch": p[0][0], "slot": p[0][1], "channel": p[0][2], "parameter_value": p[1],
                 "observations": counts[p], "following_same_changed": changed[p],
                 "animation_types": sorted(types[p]), "merged": merged[p],
                 "basis": "本曲中跨姿态一致的参数连续更新模式；第五参数引擎语义未假定"} for p in sorted(accepted)]
    return output, evidence


def transient_bridges(track: list[dict], profile: dict, start_raw: int, end_raw: int) -> list[dict]:
    """提取60ms内返回同姿态的短暂桥接；只生成备选，不直接删除歌词所需的真实元音。"""
    result = []
    for before, middle, after in zip(track, track[1:], track[2:]):
        p, m, q = before["params"], middle["params"], after["params"]
        if not start_raw <= middle["raw_time"] < end_raw:
            continue
        if (before["branch"] == middle["branch"] == after["branch"] == 0
                and p[:2] == m[:2] == q[:2] and p[2] == q[2] and p[2] != m[2]
                and p[2] in profile and m[2] in profile
                and 0 < after["raw_time"]-middle["raw_time"] <= 6000
                and after["raw_time"]-before["raw_time"] >= 12000):
            result.append({"index": middle["index"], "before": before["index"], "after": after["index"],
                           "duration_raw": after["raw_time"]-middle["raw_time"],
                           "basis": "短暂姿态返回原形的备选；必须在整行正常音节不删除的前提下匹配"})
    return result


def contextual_bridges(track: list[dict], profile: dict, start_raw: int, end_raw: int) -> list[dict]:
    """为稳定姿态间的短促返回生成备选，要求中间参数同时低于两端，不赋予第五参数引擎语义。"""
    result = []
    for before, middle, after in zip(track, track[1:], track[2:]):
        p, m, q = before["params"], middle["params"], after["params"]
        duration = after["raw_time"] - middle["raw_time"]
        span = after["raw_time"] - before["raw_time"]
        if (start_raw <= middle["raw_time"] < end_raw
                and before["branch"] == middle["branch"] == after["branch"] == 0
                and p[:2] == m[:2] == q[:2] and p[2] == q[2] and p[2] != m[2]
                and p[2] in profile and m[2] in profile
                and 6000 < duration <= 10000 and span >= 24000 and duration * 4 <= span
                and 0 <= m[4] < min(p[4], q[4])):
            result.append({"index": middle["index"], "before": before["index"], "after": after["index"],
                "duration_raw": duration, "surrounding_span_raw": span,
                "parameters": [p[4], m[4], q[4]],
                "basis": "短促姿态不超过100ms及两端跨度四分之一，原形稳定至少240ms且中间参数低于两端；完整读音复核后才可用"})
    return result
