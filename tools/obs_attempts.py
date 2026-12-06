"""按attempt_id保存冻结结果和录像去向；弃片可隔离或明确选择永久删除。"""
import json
import os
from pathlib import Path
import stat
import uuid


# 统一核验结算合同，损坏或矛盾数据一律待检查；策略4全部保留，其余编号沿用旧配置含义。
def disposition(result, policy, finished, result_seen):
    if not finished:
        return "review"
    if not result_seen:
        return "keep" if policy == 4 else "discard"
    if policy not in range(5) or len(result) != 9:
        return "review"
    valid, grade, cool, fine, safe, sad, worst, score, combo = result
    if valid != 1 or grade not in range(6) or min(cool, fine, safe, sad, worst, score, combo) < 0:
        return "review"
    if grade == 0:
        return "keep" if policy == 4 else "discard"
    perfect = grade == 5 and safe == sad == worst == 0 and cool + fine > 0
    if grade == 5 and not perfect:
        return "review"
    keep = (True, grade >= 2, perfect, perfect and fine == 0, True)[policy]
    return "keep" if keep else "discard"


# PV 录像保留策略：0=全部保留(含中途退出/切歌)，1=仅手动退出视为弃片(切歌保留)，2=仅播完整首保留(任何中断视为弃片)。
def pv_disposition(policy, finished, completed, end_reason, metadata_ready):
    if policy not in range(3):
        return "review"
    if policy == 0:
        return "keep" if metadata_ready else "review"
    if not finished:
        return "review"
    if not metadata_ready:
        if policy == 1 and end_reason == 1:
            return "discard"
        if policy == 2 and end_reason in (1, 2):
            return "discard"
        return "review"
    if completed:
        return "keep"
    if policy == 1:
        return "discard" if end_reason == 1 else "keep"
    return "discard"


# 文件结果后缀由本局真实结算决定，与用户选择的保留策略无关。
def outcome_label(context, verdict):
    if verdict == "review":
        return "待检查"
    if not context.get("result_seen"):
        return {1: "退出", 2: "重试"}.get(context.get("end_reason"), "中断")
    result = context["result"]
    if result[1] == 5 and result[3] == 0:
        return "0-FINE"
    # 评级1由游戏侧按达成率未到通关线归并而来，不是游戏显示的CHEAP。
    return ("FAILED", "NOT CLEAR", "STANDARD", "GREAT", "EXCELLENT", "PERFECT")[result[1]]


class AttemptArchive:
    """只归档OBS返回且与本次启动模板相符的文件，异常不猜路径。"""

    # 加载持久账本，恢复时将未完成尝试保守标为待检查。
    def __init__(self, path=None):
        self.path = path
        self.records = {}
        if path and path.exists():
            self.records = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(self.records, dict) or not all(isinstance(record, dict) for record in self.records.values()):
                raise RuntimeError("录制账本格式损坏，请先检查obs-attempts.json")
            for record in self.records.values():
                if record.get("state") in ("recording", "starting", "stopping", "deleting"):
                    record.update(state="review", reason="Helper重启，录制归属或封装状态未知")
            self.flush()

    # 原子替换账本，失败让调用方进入待检查而不是继续移动文件。
    def flush(self):
        if self.path:
            temp = self.path.with_suffix(".tmp")
            temp.write_text(json.dumps(self.records, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(temp, self.path)
            review = self.path.parent / "OBS待检查记录"
            for key, record in self.records.items():
                if record.get("state") == "review":
                    review.mkdir(exist_ok=True)
                    # 不使用账本键构建路径，避免外部编辑内容造成目录穿越。
                    name = uuid.uuid5(uuid.NAMESPACE_OID, key).hex + ".json"
                    (review / name).write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")

    # 在StartRecord前登记意图；token含进程和单调attempt_id，PVID不能代替尝试身份。
    def begin(self, token, context, expected):
        key = ":".join(map(str, token))
        self.records[key] = dict(context, state="starting", expected=expected, outputPath=None)
        self.flush()

    # 更新已认领尝试的快照，已经完成的记录不可被新局覆盖。
    def update(self, token, **values):
        key = ":".join(map(str, token))
        if key in self.records and self.records[key].get("state") not in ("kept", "discarded", "deleted"):
            self.records[key].update(values)
            self.flush()

    # 检查文件及祖先没有符号链接/联接点；不跟随用户设置之外的替换路径。
    @staticmethod
    def regular_path(path):
        current = path
        while True:
            info = current.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
                raise ValueError("文件路径包含链接或重解析点")
            if current == path and not stat.S_ISREG(info.st_mode):
                raise ValueError("OBS返回的不是普通文件")
            if current.parent == current:
                break
            current = current.parent

    # Windows rename拒绝覆盖；同时检查其它扩展名，碰撞只递增，不覆盖已有成片。
    def move_unique(self, token, source, folder, stem):
        if os.name != "nt":
            raise ValueError("无覆盖录像移动仅支持Windows")
        number = 1
        while True:
            candidate = stem if number == 1 else f"{stem} ({number})"
            occupied = any(file.stem.casefold() == candidate.casefold() for file in folder.iterdir())
            if occupied:
                number += 1
                continue
            target = folder / (candidate + source.suffix)
            self.update(token, intendedPath=str(target))
            try:
                source.rename(target)
                return target
            except FileExistsError:
                number += 1

    # 封装结束后才按真实outputPath处理，失败或路径不符只记录待检查，不删除其它文件。
    def finish(self, token, context, expected, output_path):
        pv = context.get("naming_mode", 2) != 2
        if pv:
            verdict = pv_disposition(
                context.get("policy", 0),
                context.get("finished", False),
                context.get("result_seen", False),
                context.get("end_reason", 0),
                context.get("metadata_ready", True),
            )
        else:
            verdict = disposition(context["result"], context["policy"], context["finished"], context["result_seen"])
        self.update(token, state="stopping", outputPath=output_path, result=context["result"], verdict=verdict)
        try:
            path = Path(output_path)
            if not path.is_absolute() or path.parent != Path(expected["directory"]) or path.stem != expected["stem"]:
                raise ValueError("返回路径与本功能启动的录像不一致")
            self.regular_path(path)
            if path.stat().st_size == 0:
                verdict = "review"
            if pv:
                if verdict == "keep":
                    label = "PV"
                elif verdict == "discard":
                    label = {1: "退出", 2: "切歌"}.get(context.get("end_reason"), "中断")
                else:
                    label = "待检查"
            else:
                label = outcome_label(context, verdict)
            stem = context.get("final_title_stem") or expected.get("title_stem", path.stem)
            if pv:
                if context.get("naming_mode") == 1 and context.get("metadata_ready"):
                    stem += "-" + ("Off Vocal" if context.get("non_vocal") else "On Vocal")
                if verdict != "keep":
                    stem += f" [{label}]"
            else:
                stem += f" [{label}]"
            self.update(token, outcome=label, verdict=verdict)
            if verdict == "keep":
                target = self.move_unique(token, path, path.parent, stem)
                self.update(token, state="kept", finalPath=str(target))
                return "已保留"
            if verdict == "discard" and context.get("discard_action", 0) == 1:
                self.update(token, state="deleting", intendedPath=str(path))
                path.unlink()
                self.update(token, state="deleted", deletedPath=str(path))
                return "已直接删除本局弃片"
            folder = path.parent / ("OBS弃片" if verdict == "discard" else "OBS待检查")
            folder.mkdir(exist_ok=True)
            if folder.is_symlink() or getattr(folder.lstat(), "st_file_attributes", 0) & 0x400:
                raise ValueError("归档目录不允许重解析点")
            target = self.move_unique(token, path, folder, stem)
            self.update(token, state="discarded" if verdict == "discard" else "review", finalPath=str(target))
            return "已移入弃片" if verdict == "discard" else "已移入待检查"
        except (OSError, ValueError) as error:
            self.update(token, state="review", reason=str(error))
            return "待检查，原文件保持"
