#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""验证真实项目往返、来源分类、重复句和非BMP边界，不以覆盖率替代听验。"""
import copy
from pathlib import Path
import sys

from export_milikara import basis, compile_line, validate_result
from milikara_bridge import WORK, api, export, read, save, utf16_offsets


# 条件和中文错误说明参数。
def require(condition: bool, message: str) -> None:
    """将合同失败定位到具体数据条件。"""
    if not condition:
        raise ValueError(message)


# 操作参数：必须拒绝的非法来源或结构修改。
def rejects(action) -> None:
    """确认未知和损坏输入不会自动成为可部署时间。"""
    try:
        action()
    except (ValueError, KeyError):
        return
    raise ValueError("应拒绝的输入被接受")


def main() -> int:
    """使用本轮四首真实快照执行有意义的来源与结构反例。"""
    sys.stdout.reconfigure(encoding="utf-8")
    checks = []
    require(utf16_offsets("A𠮷あ") == [0, 1, 3, 4], "非BMP双向边界错误")
    checks.append("非BMP UTF-16边界")
    previous = WORK / "roundtrip-validation.json"
    snapshot = Path(read(previous)["snapshot_with_manual_test"]) if previous.exists() else Path(export(45)["snapshot"])
    state, alignment, project = [read(snapshot / name) for name in ("bridge.json", "alignment.json", "project.json")]
    base = "/api/projects/" + state["project_id"]
    result = next(r for r in project["results"] if r["id"] == alignment["id"])
    edited = next(u for u in result["units"] if u["unit_id"] == "D0045L0002S001U001")
    children = [r for r in project["results"] if r.get("parent_result_id") == result["id"]]
    require(edited["start_ms"] == 23570 and edited["manual"]["locked"], "网页修改刷新后没有保存")
    require(children and any(u["unit_id"] == edited["unit_id"] and u["start_ms"] == edited["start_ms"] and u["manual"]["locked"]
                             for r in children for u in r["units"]), "局部重跑未保留锁定")
    require(result["stats"].get("adoptions", 0) > 0, "尚未实际采用局部候选")
    checks.extend(["网页修改刷新后持久化", "局部重跑保留锁定", "候选采用保留锁定"])
    require(state["lines"][11]["text"] == state["lines"][16]["text"] and state["lines"][11]["line_id"] != state["lines"][16]["line_id"], "重复副歌身份冲突")
    checks.append("重复副歌按行身份隔离")
    mapping, current = state["lines"][0], project["lyrics"]["lines"][0]
    compiled = compile_line(mapping, alignment, current)
    require(compiled["mode"] == "timed", "真实正文/Ruby未能转换")
    for kind in ("manual", "tail", "held"):
        changed = copy.deepcopy(alignment)
        unit = next(u for u in changed["units"] if u["unit_id"] == mapping["segments"][0]["unit_ids"][0])
        if kind == "manual":
            unit["manual"] = {"locked": True}
        elif kind == "tail":
            unit["tail"] = {"method": "energy"}
        else:
            unit["flags"].append("held")
        require(basis(unit) == "milikara_" + kind, "来源分类丢失")
        output = compile_line(mapping, changed, current)
        require(any(s["basis"] == "milikara_" + kind for span in output["spans"] for s in span["steps"]), "来源未传入游戏旁路")
        checks.append(kind + "来源往返")
    changed = copy.deepcopy(current)
    changed["segments"][0]["units"][0]["reading"] = "うそ"
    rejects(lambda: compile_line(mapping, alignment, changed))
    changed = copy.deepcopy(current)
    changed["segments"][0]["id"] = "foreign"
    rejects(lambda: compile_line(mapping, alignment, changed))
    unknown = copy.deepcopy(alignment["units"][0])
    unknown["start_ms"] += 1
    rejects(lambda: basis(unknown))
    old = copy.deepcopy(alignment)
    old["stats"]["imported"] = True
    rejects(lambda: validate_result(old))
    old = copy.deepcopy(alignment)
    old["backend"]["name"] = "mouth-proxy"
    rejects(lambda: validate_result(old))
    checks.extend(["改读音拒绝盲写", "结构拆并拒绝盲写", "未知修正拒绝伪装CTC", "外部导入结果拒绝自动回写", "旧口型后端拒绝伪装声学"])
    # 测试修改只用于往返验收，恢复模型时间并保留上游人工历史。
    live = api(base)["project"]
    live_unit = next(u for r in live["results"] if r["id"] == result["id"] for u in r["units"] if u["unit_id"] == edited["unit_id"])
    if live_unit.get("manual") == edited["manual"]:
        api(base + "/results/" + result["id"] + "/units/" + edited["unit_id"] + "/manual", method="DELETE")
    restored = api(base)["project"]
    restored_unit = next(u for r in restored["results"] if r["id"] == result["id"] for u in r["units"] if u["unit_id"] == edited["unit_id"])
    require(restored_unit["manual_history"], "人工历史丢失")
    if not restored_unit.get("manual"):
        require(restored_unit["start_ms"] == edited["model_start_ms"], "测试修订恢复失败")
    checks.append("测试改动恢复模型且人工历史保留")
    report = {"checks": checks, "snapshot_with_manual_test": str(snapshot), "listening_verified": False,
              "browser_test": "原版网页实际修改、刷新、局部重跑、采用", "upstream_modified": False}
    save(WORK / "roundtrip-validation.json", report)
    print(f"桥接来源与真实往返验证通过：{len(checks)}项；测试时间已恢复，人工历史保留。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
