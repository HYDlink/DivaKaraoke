#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""独立 OBS Helper：本机 Named Pipe 生命周期快照 → OBS WebSocket 5。"""
from __future__ import annotations

import argparse
import base64
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
import uuid

# 随发行包附带的 WebSocket 实现优先；不自行实现 WebSocket 帧协议。
sys.path.insert(0, str(Path(__file__).resolve().parent / "obs_runtime"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from obs_attempts import AttemptArchive
PIPE_NAME = r"\\.\pipe\DivaKaraokeObsV1"


class ObsClient:
    """只实现 OBS 官方 v5 的认证和请求包装，传输由 websocket-client 提供。"""

    # 初始化连接参数；密码不落日志，不通过游戏 IPC 传输。
    def __init__(self, host="127.0.0.1", port=4455, password=""):
        self.host, self.port, self.password = host, port, password
        self.socket = None
        self.stop_generation = 0
        # 只计已停止事件；本功能停录后要等到它被消费，迟到事件才不会被算到下一局头上。
        self.stopped_events = 0
        # 每次已停止事件携带的文件路径，供按本功能唯一临时名收尾未持有的录像。
        self.stopped_paths = []

    # 根据官方双 SHA-256 + Base64 规则生成认证字段。
    @staticmethod
    def authentication(password, salt, challenge):
        secret = base64.b64encode(hashlib.sha256((password + salt).encode()).digest()).decode()
        return base64.b64encode(hashlib.sha256((secret + challenge).encode()).digest()).decode()

    # 连接本机 OBS 并订阅录制状态事件，保留人工停止/重启的所有权边界。
    def connect(self):
        import websocket
        address = f"[{self.host}]" if ":" in self.host else self.host
        self.socket = websocket.create_connection(
            f"ws://{address}:{self.port}", timeout=1.0, http_proxy_host=None,
            http_no_proxy=[self.host], enable_multithread=True)
        try:
            hello = json.loads(self.socket.recv())
            if hello.get("op") != 0:
                raise RuntimeError("OBS 握手消息不正确")
            identify = {"rpcVersion": 1, "eventSubscriptions": 64}
            auth = hello["d"].get("authentication")
            if auth:
                identify["authentication"] = self.authentication(self.password, auth["salt"], auth["challenge"])
            self.socket.send(json.dumps({"op": 1, "d": identify}))
            if json.loads(self.socket.recv()).get("op") != 2:
                raise RuntimeError("OBS 认证未完成")
        except Exception:
            self.close()
            raise RuntimeError("OBS 连接或认证失败，请检查端口和密码") from None

    # 收集录制停止事件；人工重新录制后，不沿用上一次所有权。
    def handle_event(self, packet):
        data = packet.get("d", {})
        if packet.get("op") == 5 and data.get("eventType") == "RecordStateChanged":
            state = data.get("eventData", {}).get("outputState", "")
            if state in ("OBS_WEBSOCKET_OUTPUT_STOPPING", "OBS_WEBSOCKET_OUTPUT_STOPPED"):
                self.stop_generation += 1
            if state == "OBS_WEBSOCKET_OUTPUT_STOPPED":
                self.stopped_events += 1
                if data.get("eventData", {}).get("outputPath"):
                    self.stopped_paths.append(data["eventData"]["outputPath"])

    # 使用唯一请求编号匹配响应；超时关闭连接，防止迟到响应污染下一次请求。
    def request(self, kind, request_data=None):
        if self.socket is None:
            self.connect()
        request_id = uuid.uuid4().hex
        try:
            self.socket.settimeout(15 if kind == "StopRecord" else 3)
            data = {"requestType": kind, "requestId": request_id}
            if request_data is not None:
                data["requestData"] = request_data
            self.socket.send(json.dumps({"op": 6, "d": data}, ensure_ascii=False))
            # 停止需等待封装完成，后台管道可超时但不会重复发出启动请求。
            deadline = time.monotonic() + (15 if kind == "StopRecord" else 3)
            while time.monotonic() < deadline:
                packet = json.loads(self.socket.recv())
                self.handle_event(packet)
                if packet.get("op") == 7 and packet.get("d", {}).get("requestId") == request_id:
                    data = packet["d"]
                    if not data.get("requestStatus", {}).get("result"):
                        code = data.get("requestStatus", {}).get("code", 0)
                        raise RuntimeError(f"OBS 拒绝请求，错误编号 {code}")
                    return data.get("responseData", {})
            raise RuntimeError("OBS 响应超时")
        except Exception:
            self.close()
            raise RuntimeError("OBS 请求失败或超时；不会重试启动录制") from None

    # 关闭网络连接；重连后不自动认领未知录制。
    def close(self):
        if self.socket is not None:
            try:
                self.socket.close()
            except Exception:
                pass
        self.socket = None


# 清理 Windows 文件名并禁止 OBS 把曲名中的百分号当作日期模板。
def safe_recording_stem(title, pvid, non_vocal):
    title = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f]', "_", str(title)).replace("%", "％").strip(" .")
    # 按 UTF-16 单位限制长度，给扩展名、序号和目录留下空间。
    title = title.encode("utf-16-le")[:200].decode("utf-16-le", errors="ignore").rstrip(" .")
    if not title:
        title = f"PV{pvid:03d}"
    if re.fullmatch(r"(?i)(CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])(?:\..*)?", title):
        title = "_" + title
    return title if non_vocal is None else f"{title}-{'Off Vocal' if non_vocal else 'On Vocal'}"


# 重试续录切分依赖ffmpeg：优先随Mod附带的tools/ffmpeg.exe，其次系统PATH；都没有时退回停后立开。
def find_ffmpeg():
    bundled = Path(__file__).resolve().parent / "ffmpeg.exe"
    return str(bundled) if bundled.is_file() else shutil.which("ffmpeg")


# 不重新编码地截取一段：起点落在start之前最近的关键帧，终点到end为止，画质不变、耗时约等于拷贝。
def cut_segment(ffmpeg, source, target, start, end):
    command = [ffmpeg, "-v", "error", "-n"]
    if start is not None:
        command += ["-ss", f"{start:.3f}"]
    if end is not None:
        command += ["-to", f"{end:.3f}"]
    command += ["-i", str(source), "-map", "0", "-c", "copy", "-avoid_negative_ts", "make_zero", str(target)]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace",
                            creationflags=0x08000000 if os.name == "nt" else 0)
    if result.returncode != 0 or not Path(target).is_file() or Path(target).stat().st_size == 0:
        raise RuntimeError("ffmpeg切分失败：" + (result.stderr.strip().splitlines() or ["无输出"])[-1])


# ffprobe通常与ffmpeg同目录发布；精修需要它定位关键帧与核对时长，没有时只做快速切分。
def find_ffprobe(ffmpeg):
    if ffmpeg:
        sibling = Path(ffmpeg).with_name("ffprobe" + Path(ffmpeg).suffix)
        if sibling.is_file():
            return str(sibling)
    return shutil.which("ffprobe")


# 读取媒体信息的一个字段，失败返回None，不让探测错误中断录制流程。
def probe_value(ffprobe, path, entries, stream="v:0"):
    command = [ffprobe, "-v", "error"] + (["-select_streams", stream] if stream else []) + [
        "-show_entries", entries, "-of", "csv=p=0", str(path)]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace",
                            creationflags=0x08000000 if os.name == "nt" else 0)
    value = result.stdout.strip().splitlines()
    return value[0].strip() if result.returncode == 0 and value else None


# 找到不晚于start的最后一个关键帧时刻：快速切分正是从这里开始，精修从这里往后算偏移。
def keyframe_before(ffprobe, path, start):
    command = [ffprobe, "-v", "error", "-select_streams", "v:0", "-skip_frame", "nokey", "-show_entries", "frame=pts_time",
               "-of", "csv=p=0", "-read_intervals", f"{max(0.0, start - 5):.3f}%{start + 0.05:.3f}", str(path)]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace",
                            creationflags=0x08000000 if os.name == "nt" else 0)
    times = [float(line.strip().rstrip(",")) for line in result.stdout.split() if line.strip().rstrip(",").replace(".", "", 1).isdigit()]
    earlier = [value for value in times if value <= start + 0.001]
    return max(earlier) if earlier else None


# 按源编码格式依次尝试显卡编码器，最后才用软件编码；参数按实测p4/qp20取得几乎无损且不比原片大。
ENCODERS = {
    "hevc": [("hevc_nvenc", ["-preset", "p4", "-rc", "constqp", "-qp", "20"]), ("hevc_qsv", ["-global_quality", "20"]),
             ("hevc_amf", ["-rc", "cqp", "-qp_i", "20", "-qp_p", "20"]), ("libx265", ["-preset", "fast", "-crf", "18"])],
    "h264": [("h264_nvenc", ["-preset", "p4", "-rc", "constqp", "-qp", "20"]), ("h264_qsv", ["-global_quality", "20"]),
             ("h264_amf", ["-rc", "cqp", "-qp_i", "20", "-qp_p", "20"]), ("libx264", ["-preset", "fast", "-crf", "18"])],
    "av1": [("av1_nvenc", ["-preset", "p4", "-rc", "constqp", "-qp", "20"]), ("av1_qsv", ["-global_quality", "20"]),
            ("av1_amf", ["-rc", "cqp", "-qp_i", "20", "-qp_p", "20"])],
}


class Refiner:
    """重试切分精修：只在不录制时逐段重新编码新局开头，录制开始时挂起ffmpeg、停录后原地继续，不重做。"""

    # archive与lock共用控制器的账本和锁；ffmpeg/ffprobe由main()探测后赋值。
    def __init__(self, archive, lock, log):
        self.archive, self.lock, self.log = archive, lock, log
        self.ffmpeg = self.ffprobe = None
        self.busy = False
        self.process = None
        self.suspended = False
        self.stopping = False
        self.wake = threading.Event()
        self.encoder = None
        self.current = None

    # 账本中仍需精修且文件还在的局数，回报游戏用于面板与角落提示。
    def pending(self):
        with self.lock:
            return sum(1 for record in self.archive.records.values() if self.ready(record))

    # 只精修留在磁盘上的保留/待检查文件，弃片与已删除的不浪费显卡。
    @staticmethod
    def ready(record):
        refine = record.get("refine")
        return (isinstance(refine, dict) and refine.get("state") == "pending" and record.get("state") in ("kept", "review")
                and record.get("finalPath") and Path(record["finalPath"]).is_file())

    # 录制中挂起正在运行的ffmpeg（不占CPU与编码器），停录后恢复并继续处理积压。
    def set_busy(self, busy):
        self.busy = busy
        process = self.process
        if process is not None and process.poll() is None and os.name == "nt" and busy != self.suspended:
            getattr(ctypes.WinDLL("ntdll"), "NtSuspendProcess" if busy else "NtResumeProcess")(wintypes.HANDLE(int(process._handle)))
            self.suspended = busy
            self.log(("录制开始，精修挂起" if busy else "录制结束，精修继续") + f"：{self.current}")
        if not busy:
            self.wake.set()

    # 后台循环：被唤醒且未在录制时，逐个取出待精修的局处理。
    def loop(self):
        while not self.stopping:
            self.wake.wait(5)
            self.wake.clear()
            while not self.busy and not self.stopping:
                with self.lock:
                    job = next(((key, dict(record)) for key, record in self.archive.records.items() if self.ready(record)), None)
                if job is None:
                    break
                self.refine(*job)

    # 精修一段：从偏移处重新编码到临时文件，核对时长后原子替换快速版本；任何失败都保留快速版本。
    def refine(self, key, record):
        source = Path(record["finalPath"])
        offset = float(record["refine"]["offset"])
        temporary = source.with_name(source.stem + " [精修中]" + source.suffix)
        self.current = source.name
        temporary.unlink(missing_ok=True)
        codec = probe_value(self.ffprobe, source, "stream=codec_name")
        duration = probe_value(self.ffprobe, source, "format=duration", stream=None)
        outcome, reason = "failed", f"不支持的编码格式{codec}"
        candidates = ENCODERS.get(codec or "", [])
        if self.encoder:
            candidates = sorted(candidates, key=lambda item: item[0] != self.encoder)
        for name, options in candidates:
            # -ss放在输入之后：从头解码到偏移处再输出，音频直接拷贝也与视频同起点（放在输入前时音频不会随视频裁掉）。
            # 偏移最多约1.3秒，多解码的这一小段几乎不耗时。
            command = [self.ffmpeg, "-v", "error", "-n", "-i", str(source), "-ss", f"{offset:.3f}", "-map", "0",
                       "-c:v", name, *options, "-c:a", "copy", str(temporary)]
            self.process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                            creationflags=0x08000000 if os.name == "nt" else 0)
            self.suspended = False
            if self.busy:
                self.set_busy(True)
            _, error = self.process.communicate()
            code, self.process = self.process.returncode, None
            if self.stopping:
                temporary.unlink(missing_ok=True)
                return
            length = probe_value(self.ffprobe, temporary, "format=duration", stream=None) if code == 0 and temporary.is_file() else None
            starts = [probe_value(self.ffprobe, temporary, "stream=start_time", stream) for stream in ("v:0", "a:0")] if length else []
            # 核对：时长应恰好少掉偏移，视频与音频都从0附近开始；任何一项不符都不替换快速版本。
            synced = all(value is None or value == "N/A" or abs(float(value)) <= 0.05 for value in starts) and starts and starts[0] not in (None, "N/A")
            if length and duration and synced and abs(float(length) - (float(duration) - offset)) <= 0.15:
                if not source.is_file():
                    outcome, reason = "skipped", "精修期间原文件已被移动或删除"
                    temporary.unlink(missing_ok=True)
                    break
                os.replace(temporary, source)
                self.encoder, outcome, reason = name, "done", f"{name}，裁掉开头{offset:.2f}秒"
                break
            temporary.unlink(missing_ok=True)
            reason = f"{name}失败：" + ((error or b"").decode("utf-8", "replace").strip().splitlines() or ["时长核对不符"])[-1]
        # 归档后的记录已是终态，update会拒绝改写；精修结果只追加refine字段，直接写入后落盘。
        with self.lock:
            if key in self.archive.records:
                self.archive.records[key]["refine"] = dict(record["refine"], state=outcome, reason=reason)
                self.archive.flush()
        self.log(f"重试精修{'完成' if outcome == 'done' else '未完成，保留快速版本'}：{source.name}；{reason}")

    # 助手退出时结束正在跑的ffmpeg并删除半成品，账本仍为待精修，下次启动接着处理。
    def stop(self):
        self.stopping = True
        self.wake.set()
        process = self.process
        if process is not None and process.poll() is None:
            if self.suspended:
                ctypes.WinDLL("ntdll").NtResumeProcess(wintypes.HANDLE(int(process._handle)))
            process.terminate()


# Windows 下查询游戏进程是否已退出；权限不足(5)保守返回 False，避免误停录像。
def process_exited(pid):
    if os.name != "nt" or not pid or pid <= 0:
        return False
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel.GetExitCodeProcess.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    ctypes.set_last_error(0)
    handle = kernel.OpenProcess(0x1000, False, int(pid))
    if not handle:
        return ctypes.get_last_error() == 87
    try:
        code = wintypes.DWORD()
        ok = kernel.GetExitCodeProcess(handle, ctypes.byref(code))
        return bool(ok and code.value != 259)
    finally:
        kernel.CloseHandle(handle)


class RecordingController:
    """只控制成功 StartRecord 的本会话；失败、丢响应、重连均不猜测所有权。"""

    # 初始化去重记录、录制所有权和异常退出看门狗。
    def __init__(self, client, clock=time.monotonic, recovery_path=None, log_path=None):
        self.client, self.clock = client, clock
        self.owner = None
        self.owner_generation = None
        self.current = None
        self.attempted = None
        self.last_heartbeat = None
        self.test_counter = None
        self.status = "Helper 就绪；等待游戏连接"
        self.lock = threading.RLock()
        # 恢复日志仅保存文件名模板和配置名，不保存 OBS 密码。
        self.recovery_path = recovery_path
        self.log_path = log_path
        self.template_backup = None
        self.saved_outputs = []
        self.archive = AttemptArchive(recovery_path.with_name("obs-attempts.json") if recovery_path else None)
        self.filter_owner = None
        self.filter_incoming = None
        self.owner_expected = None
        self.last_sequence = {}
        self.last_client = None
        self.pid_exited = None
        # 上一段录像停止的起止时刻；下一段确认开始后写入切换耗时，用于定位重试时开头丢失的时间。
        self.switch_timing = None
        # 重试续录：有ffmpeg时重试不停录，chain记录同一OBS录像里每局的key与起点毫秒，最终停录后一次切开。
        # ffmpeg由main()探测后赋值；为None时保持停后立开。cutter与split_async供测试替换。
        self.ffmpeg = None
        self.cutter = cut_segment
        self.split_async = True
        self.chain = None
        self.retry_hold = None
        # 精确模式从重试切点前多少秒开始；可在obs-helper.json用refine_lead_seconds调整（0~1秒）。
        self.refine_lead = 0.2
        # 精修器与控制器共用账本和锁；keyframes可在测试中替换为假探测。
        self.refiner = Refiner(self.archive, self.lock, self.log)
        self.keyframes = lambda path, start: keyframe_before(self.refiner.ffprobe, path, start) if self.refiner.ffprobe else None
        if recovery_path is not None and recovery_path.exists():
            try:
                self.template_backup = json.loads(recovery_path.read_text(encoding="utf-8"))
            except Exception:
                raise RuntimeError("OBS 文件名恢复记录损坏，请先检查 obs-filename-recovery.json") from None

    # 日志记录每首的真实保存路径，方便核对连续两首及实际输出结果。
    def log(self, message):
        if self.log_path is not None:
            try:
                with self.log_path.open("a", encoding="utf-8") as output:
                    output.write(time.strftime("%Y-%m-%d %H:%M:%S ") + message + "\n")
            except OSError:
                self.status += "；日志写入失败"

    # 使用 OBS 官方配置请求包装，删除原本不存在的值时传入空值。
    def set_template(self, value):
        self.client.request("SetProfileParameter", {"parameterCategory": "Output",
            "parameterName": "FilenameFormatting", "parameterValue": value})

    # 模板恢复必须针对同一配置；用户手动修改的模板不覆盖。
    def restore_template(self):
        if self.template_backup is None:
            return True
        try:
            backup = self.template_backup
            profile = self.client.request("GetProfileList")["currentProfileName"]
            if profile != backup["profile"]:
                self.status = "OBS 已切换配置；等待回到原配置后恢复文件名模板"
                return False
            current = self.client.request("GetProfileParameter", {"parameterCategory": "Output",
                "parameterName": "FilenameFormatting"}).get("parameterValue")
            if current == backup["temporary"]:
                self.set_template(backup["original"])
            if self.recovery_path is not None:
                self.recovery_path.unlink(missing_ok=True)
            self.template_backup = None
            return True
        except Exception:
            self.status = "OBS 文件名模板恢复待处理；重连后继续恢复"
            return False

    # 同名检查输出目录全部扩展名；已移走或已删除的名字不再凭历史占位递增。
    def prepare_filename(self, title, pvid, non_vocal):
        directory = Path(self.client.request("GetRecordDirectory")["recordDirectory"])
        existing = {path.stem.casefold() for path in directory.iterdir() if path.is_file()}
        title_stem = safe_recording_stem(title, pvid, None)
        stem = safe_recording_stem(title, pvid, non_vocal)
        # 游戏录像结束后按结果改名；录制期间的临时名带8位随机十六进制，按名收尾时只能对应这一局。
        # 仅靠磁盘查重不够：账本里未收尾的旧局可能用过同一个「曲名 [录制中]」，文件移走后名字会被新局重用。
        if self.filter_incoming:
            stem = self.temporary_stem(title_stem, existing)
        candidate, number = stem, 1
        while candidate.casefold() in existing:
            number += 1
            candidate = f"{stem} ({number})"
        profile = self.client.request("GetProfileList")["currentProfileName"]
        original = self.client.request("GetProfileParameter", {"parameterCategory": "Output",
            "parameterName": "FilenameFormatting"}).get("parameterValue")
        self.template_backup = {"profile": profile, "original": original, "temporary": candidate}
        self.prepared_expected = {"directory": str(directory), "stem": candidate, "title_stem": title_stem}
        if self.filter_incoming:
            self.archive.begin(self.filter_incoming["token"], self.filter_incoming, self.prepared_expected)
        # 必须先持久化再修改 OBS，Helper 异常退出后仍可恢复。
        if self.recovery_path is not None:
            self.recovery_path.write_text(json.dumps(self.template_backup, ensure_ascii=False, indent=2), encoding="utf-8")
        self.set_template(candidate)
        return candidate

    # 生成本局唯一临时名：避开磁盘已有文件与账本中未收尾旧局用过的名字。
    def temporary_stem(self, title_stem, existing):
        used = {record["expected"]["stem"].casefold() for record in self.archive.records.values()
                if record.get("expected") and not record.get("outputPath")}
        stem = f"{title_stem} [录制中-{uuid.uuid4().hex[:8]}]"
        while stem.casefold() in existing or stem.casefold() in used:
            stem = f"{title_stem} [录制中-{uuid.uuid4().hex[:8]}]"
        return stem

    # 本局以重试结束时不停录，只记下OBS已录时长作为切点，等新一局接上同一录像。
    def hold_for_retry(self, token, enabled):
        if self.retry_hold and self.retry_hold["token"] == token:
            return True
        context = self.filter_owner
        if (not self.ffmpeg or not enabled or self.owner != token or not context or not context.get("finished") or context.get("retry_restart")
                or context.get("end_reason") != 2 or context.get("naming_mode", 2) != 2):
            return False
        status = self.record_status()
        if self.owner != token or not status.get("outputActive") or not isinstance(status.get("outputDuration"), (int, float)):
            return False
        if self.chain is None:
            self.chain = [{"key": ":".join(map(str, token)), "start_ms": 0}]
        self.retry_hold = {"token": token, "at_ms": status["outputDuration"], "deadline": self.clock() + 5}
        self.log(f"重试：保持录制不停，切点{status['outputDuration']}ms")
        return True

    # 同一首重试的新一局直接接上正在录的同一OBS录像，不发StartRecord，开头一帧不丢。
    def continue_retry(self, token, enabled, active, title, pvid):
        hold = self.retry_hold
        if (not hold or not enabled or not active or not self.filter_incoming or self.owner != hold["token"]
                or token[0] != hold["token"][0] or token[2] != hold["token"][2] or not self.owner_expected):
            return False
        directory = Path(self.owner_expected["directory"])
        existing = {path.stem.casefold() for path in directory.iterdir() if path.is_file()}
        title_stem = safe_recording_stem(title, pvid, None)
        expected = {"directory": str(directory), "stem": self.temporary_stem(title_stem, existing), "title_stem": title_stem}
        self.archive.begin(token, self.filter_incoming, expected)
        self.prepared_expected = expected
        self.chain.append({"key": ":".join(map(str, token)), "start_ms": hold["at_ms"]})
        head = tuple(int(part) for part in self.chain[0]["key"].split(":"))
        self.archive.update(head, chain=self.chain)
        self.current = self.attempted = self.owner = token
        self.filter_owner = None
        self.retry_hold = None
        self.status = f"重试续录 PV{pvid:03d}：不停录，结束后按切点分开"
        self.log(self.status)
        return True

    # 把一个含多局的录像无损切成每局一个文件，再逐局按结果命名归档；失败时保留整段并全部待检查。
    def split_chain(self, combined, chain):
        source = Path(combined)
        work = source.with_name(source.stem + " [切分中]" + source.suffix)
        created = []
        try:
            for attempt in range(50):
                try:
                    source.rename(work)
                    break
                except PermissionError:
                    if attempt == 49:
                        raise
                    time.sleep(0.1)
            with self.lock:
                records = [(item, dict(self.archive.records[item["key"]])) for item in chain]
            plans = []
            for index, (item, record) in enumerate(records):
                # 新局从切点前0.3秒（且至少比精修起点早0.1秒）之前的关键帧开始，上一局延到切点后0.3秒，两段略有重叠、任何画面都不丢。
                start = max(0.0, item["start_ms"] / 1000 - max(0.3, self.refine_lead + 0.1)) if index else None
                end = chain[index + 1]["start_ms"] / 1000 + 0.3 if index + 1 < len(chain) else None
                target = Path(record["expected"]["directory"]) / (record["expected"]["stem"] + source.suffix)
                # 精确模式：记下快速版本开头多出的长度，离开曲目后再精修；精确起点取切点前refine_lead秒以免切到第一拍。
                refine = None
                if index and (record.get("context") or record).get("refine_mode"):
                    keyframe = self.keyframes(work, start)
                    offset = item["start_ms"] / 1000 - self.refine_lead - keyframe if keyframe is not None else None
                    refine = {"state": "pending", "offset": round(offset, 3)} if offset and offset > 0.02 else None
                self.cutter(self.ffmpeg, work, target, start, end)
                created.append(target)
                plans.append((item["key"], record, target, refine))
        except Exception as error:
            for target in created:
                target.unlink(missing_ok=True)
            with self.lock:
                for item in chain:
                    self.archive.update(tuple(int(part) for part in item["key"].split(":")), state="review",
                                        reason=f"重试录像切分失败，整段保留为{work if work.exists() else source}：{error}")
                self.log(f"重试录像切分失败，整段保留：{work if work.exists() else source}；{error}")
            return
        with self.lock:
            for key, record, target, refine in plans:
                token = tuple(int(part) for part in key.split(":"))
                current = self.archive.records.get(key, record)
                if refine:
                    self.archive.update(token, refine=refine)
                outcome = self.archive.finish(token, current.get("context") or current, record["expected"], str(target))
                final = self.archive.records.get(key, {}).get("finalPath")
                self.log(f"重试切分：{target.name}；{outcome}" + (f"；最终文件：{final}" if final else "")
                         + ("；离开曲目后精修开头" if refine and self.refiner.ready(self.archive.records.get(key, {})) else ""))
            work.unlink()
        self.refiner.wake.set()

    # 切分可能耗时数秒，放到后台线程，不阻塞管道和下一局开录。
    def start_split(self, combined, chain):
        self.log(f"开始切分重试录像：{len(chain)}局，{combined}")
        if self.split_async:
            threading.Thread(target=self.split_chain, args=(combined, chain), daemon=False).start()
        else:
            self.split_chain(combined, chain)

    # 查询录制状态并撤销用户已经停止的旧会话所有权。
    def record_status(self):
        was_connected = self.client.socket is not None
        result = self.client.request("GetRecordStatus")
        if self.owner is not None and (not was_connected or
                self.client.stop_generation != self.owner_generation or not result.get("outputActive")):
            self.log(f"释放录制归属：连接{'曾中断' if not was_connected else '正常'}，"
                     f"停止事件{'有变化' if self.client.stop_generation != self.owner_generation else '无变化'}，"
                     f"OBS{'仍在录制' if result.get('outputActive') else '已停止录制'}")
            if self.filter_owner:
                self.archive.update(self.owner, state="review", reason="OBS连接或所有权变化，不能处理未知录像")
                self.filter_owner = None
            self.owner = None
            self.owner_generation = None
            self.chain = None
            self.retry_hold = None
            self.refiner.set_busy(False)
            self.restore_template()
        self.adopt_stopped()
        return result

    # 任何来源（含人工停止）结束的录像，只要路径正是本功能给某局设定的唯一临时名，就按该局已知结果收尾。
    # 归属判断再出错也不会把文件永远留在「录制中」；不匹配的路径一律不碰。
    def adopt_stopped(self):
        while self.client.stopped_paths:
            path = Path(self.client.stopped_paths.pop(0))
            for key, record in list(self.archive.records.items()):
                expected = record.get("expected")
                if (not expected or record.get("outputPath") or record.get("state") not in ("starting", "recording", "review")
                        or path.parent != Path(expected["directory"]) or path.stem != expected["stem"]):
                    continue
                if len(record.get("chain") or []) > 1:
                    self.start_split(str(path), record["chain"])
                    break
                token = tuple(int(part) for part in key.split(":"))
                outcome = self.archive.finish(token, record.get("context") or record, expected, str(path))
                final = self.archive.records.get(key, {}).get("finalPath")
                self.log(f"按临时文件名收尾未持有的录像：{path}；{outcome}" + (f"；最终文件：{final}" if final else ""))
                break

    # 仅在连接连续、未发生停止事件且本功能仍拥有当前录制时停止。
    def stop_owned(self):
        if self.owner is None:
            return
        token, context, expected = self.owner, self.filter_owner, self.owner_expected
        chain = self.chain if self.chain and len(self.chain) > 1 else None
        saved = None
        try:
            result = self.record_status()
            if self.owner is not None and result.get("outputActive"):
                stopped_before = self.client.stopped_events
                saved = self.client.request("StopRecord").get("outputPath", "")
                self.status = "录制已停止，继续待命" + (f"；文件：{saved}" if saved else "；OBS 未返回保存路径，需检查")
                if saved:
                    self.saved_outputs.append(saved)
                self.log(self.status)
                # StopRecord 返回路径早于输出完全停止，必须等封装收尾再启动下一首。
                deadline = time.monotonic() + 15
                while self.client.request("GetRecordStatus").get("outputActive"):
                    if time.monotonic() >= deadline:
                        raise RuntimeError("OBS 停止封装尚未完成")
                    time.sleep(0.01)
                # 状态查询可能早于已停止事件到达；重试立刻开下一局时，迟到事件曾被误判为人工停止。
                while self.client.stopped_events == stopped_before and time.monotonic() < deadline:
                    self.client.request("GetRecordStatus")
                    time.sleep(0.01)
                # 本次停止由下面直接收尾，事件里的同一路径不再交给按名收尾。
                self.client.stopped_paths[:] = [item for item in self.client.stopped_paths if not saved or Path(item) != Path(saved)]
                if chain and saved:
                    self.start_split(saved, chain)
                    self.status += "；正在后台切分重试录像"
                elif context:
                    if saved:
                        outcome = self.archive.finish(token, context, expected, saved)
                        record = self.archive.records.get(":".join(map(str, token)), {})
                        title_stem = context.get("final_title_stem") or (expected or {}).get("title_stem") or Path(saved).stem
                        if record.get("state") == "deleted":
                            self.status = f"录制已停止，继续待命；已直接删除弃片：{title_stem}"
                        elif record.get("finalPath"):
                            self.status = f"录制已停止，继续待命；{outcome}：{record['finalPath']}"
                        else:
                            self.status = f"录制已停止，继续待命；{outcome}；文件：{saved}"
                        self.log(self.status)
                    else:
                        self.archive.update(token, state="review", reason="StopRecord未返回outputPath")
        except Exception:
            self.status = "OBS 已断开；录制所有权已释放，请在 OBS 检查录制"
            if context:
                self.archive.update(token, state="review", outputPath=saved, reason="OBS断线或封装状态未确认，禁止移动文件")
        finally:
            self.owner = None
            self.owner_generation = None
            self.filter_owner = None
            self.owner_expected = None
            self.chain = None
            self.retry_hold = None
            self.refiner.set_busy(False)
            self.restore_template()

    # v3快照按序号幂等处理，上一局终态确认后才能处理重试的新attempt。
    def process_filtered(self, pid, epoch, enabled, active, pvid, test_counter, title, non_vocal, sequence, values, sent_at=None, launch_id=0, discard_action=0, end_reason=0, naming_mode=2, metadata_ready=True, refine=0):
        with self.lock:
            self.last_heartbeat = self.clock()
            sequence_key = (pid, launch_id)
            if self.last_client != sequence_key:
                if self.last_client is not None and not active and self.owner is None:
                    self.status = "Helper 已连接；待命中"
                self.last_client = sequence_key
            if sequence <= self.last_sequence.get(sequence_key, -1):
                if sequence == self.last_sequence.get(sequence_key) and self.current == (pid, epoch, pvid):
                    return self.process(pid, epoch, enabled, active, pvid, test_counter, title, non_vocal)
                return self.status
            seen, finished, policy, claimed, *result = values
            if seen not in (0, 1) or finished not in (0, 1) or policy not in range(5) or claimed not in range(4) or discard_action not in (0, 1) or end_reason not in (0, 1, 2) or naming_mode not in (0, 1, 2) or (finished and active):
                raise ValueError("无效的打歌状态合同")
            token = (pid, epoch, pvid)
            context = {"token": token, "attempt_id": f"{pid}:{epoch}", "pvid": pvid,
                       "title": title, "policy": policy, "result_seen": bool(seen),
                       "finished": bool(finished), "result": result, "discard_action": discard_action, "end_reason": end_reason,
                       "naming_mode": naming_mode, "metadata_ready": bool(metadata_ready), "non_vocal": non_vocal,
                       "final_title_stem": safe_recording_stem(title, pvid, None) if metadata_ready else None,
                       "refine_mode": refine == 1, "retry_restart": refine == 2}
            key = ":".join(map(str, token))
            if self.current != token and self.owner != token and key in self.archive.records:
                self.stop_owned()
                self.current = self.attempted = token
                self.last_sequence[sequence_key] = sequence
                self.status = "本局存在恢复记录，待检查；不重新认领或补录"
                return self.status
            if active and self.owner != token and self.attempted != token and sent_at is not None and abs(time.time() * 1000 - sent_at) > 8000:
                self.stop_owned()
                self.archive.begin(token, context, None)
                self.archive.update(token, state="review", reason="启动快照延迟过长，避免把半局补录当完整录像")
                self.current = self.attempted = token
                self.last_sequence[sequence_key] = sequence
                self.status = "本局启动通知已过期，跳过补录并待检查"
                return self.status
            if self.owner == token and self.filter_owner:
                # 已收到的最终成绩不可被之后的准备/旧帧覆盖。
                if not self.filter_owner["finished"]:
                    self.filter_owner = context
                    self.archive.update(token, context=context)
            elif self.attempted == token and key in self.archive.records:
                # 失去归属后仍记录本局进展，人工停止或按名收尾时才能用上真实结果。
                if not (self.archive.records[key].get("context") or {}).get("finished"):
                    self.archive.update(token, context=context)
            self.filter_incoming = context
            try:
                status = self.process(pid, epoch, enabled, active, pvid, test_counter, title, non_vocal)
                if self.owner == token and not self.filter_owner:
                    self.filter_owner = context
                    self.owner_expected = self.prepared_expected.copy()
                    self.archive.update(token, state="recording")
                elif self.owner != token and self.attempted == token:
                    key = ":".join(map(str, token))
                    record = self.archive.records.get(key)
                    if record and record.get("state") == "starting":
                        self.archive.update(token, state="review", reason="StartRecord失败或响应丢失，不能猜测录像归属")
                self.last_sequence[sequence_key] = sequence
                return status
            finally:
                self.filter_incoming = None

    # 接受一份快照；暂停时 active 保持真，不停止也不重复开始。
    def process(self, pid, epoch, enabled, active, pvid, test_counter, title="", non_vocal=False):
        with self.lock:
            token = (pid, epoch, pvid)
            self.last_heartbeat = self.clock()
            if token != self.current and self.continue_retry(token, enabled, active, title, pvid):
                return self.status
            if token != self.current:
                began = time.monotonic() if self.owner is not None else None
                self.stop_owned()
                self.switch_timing = (began, time.monotonic()) if began is not None else None
                if self.current is not None and self.current[0] != pid and not active and self.owner is None:
                    self.status = "Helper 已连接；待命中"
                self.current = token
                self.attempted = None
            if self.test_counter != (pid, test_counter):
                self.test_counter = (pid, test_counter)
                if test_counter:
                    try:
                        self.record_status()
                        self.status = "OBS 已连接，认证成功"
                    except Exception:
                        self.status = "OBS 连接失败，请检查 OBS WebSocket 服务和 Helper 密码"
            if not enabled or not active:
                if self.hold_for_retry(token, enabled):
                    return self.status
                self.stop_owned()
                self.restore_template()
                self.pump()
                return self.status
            if self.attempted == token:
                # 断联或未知录像释放所有权后，心跳仍继续恢复模板，但不重启或停止录像。
                if self.owner is None and self.template_backup is not None:
                    self.restore_template()
                if self.owner:
                    try:
                        self.record_status()
                        if not self.owner:
                            self.status = "录制已由用户停止或重启；本 PV 不再干预"
                    except Exception:
                        self.owner = None
                        self.status = "OBS 断线；不重启本 PV 录制，请在 OBS 检查"
                else:
                    self.pump()
                return self.status
            # 先标记尝试，StartRecord 丢响应时本会话绝不重复尝试或停止未知录制。
            self.attempted = token
            try:
                if not self.restore_template():
                    return self.status
                if self.record_status().get("outputActive"):
                    self.status = "OBS 已有人工录制；本 PV 跳过自动录制"
                    return self.status
                filename = self.prepare_filename(title, pvid, non_vocal)
                # 修改模板后再次核对，避免配置请求期间人工启动的录像被认领。
                if self.record_status().get("outputActive"):
                    self.status = "OBS 已开始人工录制；本 PV 跳过自动录制"
                    self.restore_template()
                    return self.status
                self.client.request("StartRecord")
                self.owner = token
                # StartRecord只表示受理，OBS异步启动；刚发出时查询仍是未录制，曾被误判为人工停止。
                # 确认真正在录后才以当时的停止事件计数作为归属基线。
                deadline = time.monotonic() + 10
                while not self.client.request("GetRecordStatus").get("outputActive"):
                    if time.monotonic() >= deadline:
                        raise RuntimeError("OBS 启动录制未确认")
                    time.sleep(0.01)
                self.owner_generation = self.client.stop_generation
                self.refiner.set_busy(True)
                self.status = f"正在自动录制 PV{pvid:03d}；文件名：{filename}"
                self.log(self.status)
                if self.switch_timing:
                    began, stopped = self.switch_timing
                    now = time.monotonic()
                    self.log(f"切换耗时：停止旧录像{(stopped - began) * 1000:.0f}ms，开始新录像{(now - stopped) * 1000:.0f}ms，"
                             f"合计{(now - began) * 1000:.0f}ms")
                self.switch_timing = None
            except Exception:
                self.owner = None
                self.status = "录制启动失败或响应丢失；本 PV 不重试，请在 OBS 检查"
                self.restore_template()
            return self.status

    # 不持有录制时也消费OBS事件，按临时文件名收尾已被停止的本功能录像；连接断开时不为此重连。
    def pump(self):
        if self.client.socket is None:
            return
        try:
            self.record_status()
        except Exception:
            pass

    # 游戏崩溃、退出或心跳中断超过八秒时收尾自己拥有的录制。
    def watchdog(self):
        with self.lock:
            # 重试后迟迟没有新一局接上（取消或游戏异常），按普通结束停录并切分已有各局。
            if self.retry_hold and self.clock() > self.retry_hold["deadline"]:
                self.stop_owned()
            tracked_pid = (self.owner[0] if self.owner is not None else
                           (self.last_client[0] if self.last_client is not None else
                            (self.current[0] if self.current is not None else None)))
            if (self.owner is not None or self.last_heartbeat is not None) and self.pid_exited and tracked_pid and self.pid_exited(tracked_pid):
                if self.owner is not None:
                    self.log(f"检测到游戏进程({tracked_pid})已退出，立即停止本功能录制")
                    self.stop_owned()
                self.restore_template()
                self.last_heartbeat = None
                self.status = "Helper 就绪；等待游戏连接"
                return
            if self.last_heartbeat is not None and self.clock() - self.last_heartbeat > 8:
                self.stop_owned()
                self.restore_template()
                self.last_heartbeat = None
                self.status = "Helper 就绪；等待游戏连接"

    # Helper 正常退出时尽力完成本功能录制收尾。
    def shutdown(self):
        self.refiner.stop()
        with self.lock:
            self.stop_owned()
            self.restore_template()
            self.client.close()


# 使用 Windows 原生消息管道，拒绝远程客户端；一个快照对应一个短连接。
def serve_pipe(controller, stopping):
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateNamedPipeW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                      wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
    kernel.CreateNamedPipeW.restype = wintypes.HANDLE
    kernel.ConnectNamedPipe.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
    kernel.ReadFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                               ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
    kernel.WriteFile.argtypes = kernel.ReadFile.argtypes
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.DisconnectNamedPipe.argtypes = [wintypes.HANDLE]
    kernel.FlushFileBuffers.argtypes = [wintypes.HANDLE]
    invalid = ctypes.c_void_p(-1).value
    while not stopping.is_set():
        # FIRST_PIPE_INSTANCE 防止第二个 Helper 认领相同名称；默认 ACL 保持本机权限。
        pipe = kernel.CreateNamedPipeW(PIPE_NAME, 0x3 | 0x80000, 0x4 | 0x2 | 0x8, 1, 4096, 4096, 0, None)
        if pipe == invalid:
            print("无法创建本机管道；可能已有 Helper 正在运行", flush=True)
            stopping.set()
            return
        try:
            if not kernel.ConnectNamedPipe(pipe, None) and ctypes.get_last_error() != 535:
                continue
            buffer = ctypes.create_string_buffer(4096)
            count = wintypes.DWORD()
            if kernel.ReadFile(pipe, buffer, 4095, ctypes.byref(count), None):
                try:
                    parts = buffer.raw[:count.value].decode("ascii").strip().split()
                    if not ((len(parts) == 7 and parts[0] == "v1") or (len(parts) == 9 and parts[0] == "v2") or
                            (len(parts) == 26 and parts[0] == "v3") or (len(parts) == 28 and parts[0] == "v4") or
                            (len(parts) == 29 and parts[0] == "v5") or (len(parts) == 30 and parts[0] in ("v6", "v7"))):
                        raise ValueError()
                    pid, epoch, enabled, active, pvid, test = map(int, parts[1:7])
                    if pid <= 0 or epoch < 0 or enabled not in (0, 1) or active not in (0, 1):
                        raise ValueError()
                    title, non_vocal = "", False
                    if parts[0] in ("v2", "v3", "v4", "v5", "v6", "v7"):
                        if parts[7] not in ("0", "1"):
                            raise ValueError()
                        title = "" if parts[8] == "-" else bytes.fromhex(parts[8]).decode("utf-8")
                        non_vocal = parts[7] == "1"
                    if parts[0] in ("v3", "v4", "v5", "v6", "v7"):
                        sequence = int(parts[9])
                        naming_mode = 2 if parts[0] == "v3" else int(parts[26])
                        end_reason = 0 if parts[0] == "v3" else int(parts[27])
                        ready = int(parts[28]) if parts[0] in ("v5", "v6", "v7") else 1
                        # v6/v7末字段为重试切分方式：0快速、1精确、2直接重录。
                        refine = int(parts[29]) if parts[0] in ("v6", "v7") else 0
                        if ready not in (0, 1) or refine not in (0, 1, 2):
                            raise ValueError("无效的播放确认字段")
                        if sequence < 1 or naming_mode not in (0, 1, 2) or end_reason not in (0, 1, 2):
                            raise ValueError("无效attempt身份")
                        if naming_mode == 2 or (parts[0] in ("v5", "v6", "v7") and epoch >= 1 and pvid >= 1):
                            if epoch < 1 or pvid < 1:
                                raise ValueError("无效游戏attempt身份")
                            values = list(map(int, parts[10:23]))
                            if naming_mode != 2 and parts[0] != "v7":
                                values[2] = 0
                            reply = controller.process_filtered(pid, epoch, bool(enabled), bool(active), pvid, test,
                                title, non_vocal if naming_mode == 1 else None, sequence, values,
                                int(parts[23]), int(parts[24]), int(parts[25]), end_reason, naming_mode, bool(ready), refine)
                        else:
                            reply = controller.process(pid, epoch, bool(enabled), bool(active), pvid, test,
                                title, non_vocal if naming_mode == 1 else None)
                        # v6/v7回复多带剩余精修段数，游戏据此显示面板状态与不录制时的角落提示。
                        reply = f"{parts[0]}ok {sequence} " + (f"R{controller.refiner.pending()} " if parts[0] in ("v6", "v7") else "") + reply
                    else:
                        reply = controller.process(pid, epoch, bool(enabled), bool(active), pvid, test, title, non_vocal)
                except Exception:
                    reply = "Helper 收到无效快照，已忽略"
                payload = reply[:500].encode("utf-8")
                kernel.WriteFile(pipe, payload, len(payload), ctypes.byref(count), None)
                # 等客户端读完再断开，避免未读状态消息被管道断开丢弃。
                kernel.FlushFileBuffers(pipe)
        finally:
            kernel.DisconnectNamedPipe(pipe)
            kernel.CloseHandle(pipe)


# 读取 Helper 独立 JSON 设置，仅支持本机 OBS，避免误连接其他机器。
def load_settings(path):
    if not path.exists():
        raise RuntimeError("缺少 Helper 配置，请复制 obs-helper.example.json 为 obs-helper.json 后填写密码")
    data = json.loads(path.read_text(encoding="utf-8"))
    host = data.get("host", "127.0.0.1")
    port = data.get("port", 4455)
    if host not in ("127.0.0.1", "localhost", "::1") or not isinstance(port, int) or not 1 <= port <= 65535:
        raise RuntimeError("Helper 配置只允许本机地址与有效端口")
    return host, port, str(data.get("password", ""))


# 运行后台管道服务；主线程保留可用的 Ctrl+C 与看门狗。
def main():
    # 统一中文控制台编码，避免 Windows 默认代码页乱码。
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="DIVA PV 自动录制独立 OBS Helper", add_help=False)
    # 配置文件参数：保存本机 OBS 地址、端口与密码，不作为输出结果文件。
    parser.add_argument("--config", type=Path, default=Path(__file__).with_name("obs-helper.json"), help="Helper 私有 JSON 配置文件")
    parser.add_argument("--help", action="store_true", help="显示中文帮助")
    args = parser.parse_args()
    if args.help:
        print("独立 OBS Helper\n命令：python tools/obs_helper.py\n可选参数：--config 配置文件路径")
        return 0
    if os.name != "nt":
        print("OBS Helper 的本机管道只支持 Windows")
        return 1
    try:
        import websocket
        host, port, password = load_settings(args.config)
    except ImportError:
        print("缺少 WebSocket 依赖，请安装 tools/obs-requirements.txt 中的依赖")
        return 1
    except Exception as error:
        print("Helper 配置未就绪：" + (str(error) if isinstance(error, RuntimeError) else "请检查 JSON 文件格式"))
        return 1
    # 整个助手进程持有唯一互斥体，避免两份安装路径在管道连接间隙交替接管。
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    kernel.CreateMutexW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    ctypes.set_last_error(0)
    ctypes.set_last_error(0)
    instance = kernel.CreateMutexW(None, False, "Local\\DivaObsRecorderHelperV3")
    if not instance:
        print("录制助手单实例初始化失败")
        return 1
    if ctypes.get_last_error() == 183:
        kernel.CloseHandle(instance)
        print("录制助手已在运行，请直接在游戏测试连接")
        return 0
    try:
        controller = RecordingController(ObsClient(host, port, password),
            recovery_path=args.config.with_name("obs-filename-recovery.json"),
            log_path=args.config.with_name("obs-recordings.log"))
    except (RuntimeError, ValueError, OSError) as error:
        print(str(error))
        kernel.CloseHandle(instance)
        return 1
    controller.ffmpeg = find_ffmpeg()
    controller.pid_exited = process_exited
    lead = json.loads(args.config.read_text(encoding="utf-8")).get("refine_lead_seconds")
    if isinstance(lead, (int, float)) and 0 <= lead <= 1:
        controller.refine_lead = float(lead)
    controller.refiner.ffmpeg, controller.refiner.ffprobe = controller.ffmpeg, find_ffprobe(controller.ffmpeg)
    threading.Thread(target=controller.refiner.loop, daemon=True).start()
    controller.refiner.wake.set()
    print("重试续录：" + ("已找到ffmpeg，重试时不停录、结束后无损切分" if controller.ffmpeg else "未找到ffmpeg，重试时停后立开（开头约丢0.35秒）"), flush=True)
    stopping = threading.Event()
    thread = threading.Thread(target=serve_pipe, args=(controller, stopping), daemon=True)
    thread.start()
    print("OBS Helper 已启动；在游戏 PV 工具面板测试连接并启用自动录制。按 Ctrl+C 退出。", flush=True)
    try:
        while not stopping.wait(0.5):
            controller.watchdog()
    except KeyboardInterrupt:
        print("正在结束 Helper 并收尾本功能录制", flush=True)
    finally:
        stopping.set()
        controller.shutdown()
        kernel.CloseHandle(instance)
    return 0


if __name__ == "__main__":
    sys.exit(main())
