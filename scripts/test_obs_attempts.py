"""真实文件隔离与模拟OBS的attempt回归；不连接或操控真实OBS。"""
import json
from pathlib import Path
import re
import tempfile
import time
import test_obs_helper as fixtures

helper = fixtures.helper
from obs_attempts import AttemptArchive, disposition, pv_disposition


# 构造合法但完全隔离的结算样本，不伪造游戏成绩。
def sample(grade=5, fine=0):
    return [1, grade, 100, fine, 0, 0, 0, 12345, 100 + fine]


# 将一次完整v3语义快照送入生产控制器，phase参数标记是否真正结束。
def send(controller, sequence, epoch=1, active=True, seen=False, finished=False, policy=0, result=None, discard_action=0, end_reason=0, naming_mode=2, metadata_ready=True, title="测试曲", non_vocal=False, refine=False):
    values = [int(seen), int(finished), policy, 0, *(result if result is not None else [0, -1, 0, 0, 0, 0, 0, -1, 0])]
    return controller.process_filtered(999, epoch, True, active, 42, 0, title, non_vocal, sequence, values,
                                       discard_action=discard_action, end_reason=end_reason, naming_mode=naming_mode, metadata_ready=metadata_ready, refine=refine)


# 永久删除仅处理已确认弃片；坏成绩、外来路径和删除失败必须保守保留。
def test_direct_delete_safety():
    from unittest.mock import patch
    obs = fixtures.FakeObs()
    controller = helper.RecordingController(obs)
    send(controller, 1, discard_action=1)
    send(controller, 2, active=False, finished=True, seen=True, result=sample(0), discard_action=1)
    record = controller.archive.records["999:1:42"]
    assert record["state"] == "deleted" and not Path(record["deletedPath"]).exists()
    send(controller, 2, active=False, finished=True, seen=True, result=sample(0), discard_action=1)
    assert obs.calls.count("StopRecord") == 1
    for invalid in (True, False):
        obs = fixtures.FakeObs()
        controller = helper.RecordingController(obs)
        send(controller, 1, discard_action=1)
        if invalid:
            send(controller, 2, active=False, seen=True, finished=True, discard_action=1)
        else:
            with patch.object(Path, "unlink", side_effect=PermissionError("模拟文件占用")):
                send(controller, 2, active=False, finished=True, discard_action=1)
        record = controller.archive.records["999:1:42"]
        assert record["state"] == "review"
        assert Path(record.get("finalPath") or record["outputPath"]).exists()
    with tempfile.TemporaryDirectory() as root:
        path = Path(root) / "attempts.json"
        archive = AttemptArchive(path)
        archive.begin((999, 1, 42), {}, None)
        archive.update((999, 1, 42), state="deleting")
        assert AttemptArchive(path).records["999:1:42"]["state"] == "review"


# 覆盖四策略、FAILED、CHEAP、PERFECT与坏数据的完整分类矩阵。
def test_policies():
    for policy in range(4):
        assert disposition(sample(0), policy, True, True) == "discard"
        assert disposition(sample(), policy, True, False) == "discard"
        assert disposition(sample(), policy, False, True) == "review"
        assert disposition([0] + sample()[1:], policy, True, True) == "review"
        assert disposition(sample(), policy, True, True) == "keep"
    assert disposition(sample(1), 0, True, True) == "keep"
    # 全部保留：FAILED、退出/重试都保留，未完成或坏数据仍待检查。
    assert disposition(sample(0), 4, True, True) == "keep"
    assert disposition(sample(), 4, True, False) == "keep"
    assert disposition(sample(1), 4, True, True) == "keep"
    assert disposition(sample(), 4, False, True) == "review"
    assert disposition([0] + sample()[1:], 4, True, True) == "review"
    assert disposition(sample(), 5, True, True) == "review"
    assert disposition(sample(1), 1, True, True) == "discard"
    assert disposition(sample(3), 1, True, True) == "keep"
    assert disposition(sample(3), 2, True, True) == "discard"
    assert disposition(sample(fine=1), 2, True, True) == "keep"
    assert disposition(sample(fine=1), 3, True, True) == "discard"
    bad = sample()
    bad[4] = 1
    assert disposition(bad, 0, True, True) == "review"


# 结算后停留与重播保留前局；中途重试只弃掉本次未完成录像。
def test_result_retry_and_abort():
    obs = fixtures.FakeObs()
    controller = helper.RecordingController(obs)
    send(controller, 1, policy=2)
    send(controller, 2, seen=True, policy=2, result=sample(fine=1))
    assert obs.calls.count("StopRecord") == 0
    send(controller, 3, active=False, seen=True, finished=True, policy=2, result=sample(fine=1))
    first = Path(controller.archive.records["999:1:42"]["finalPath"])
    assert first.exists() and controller.archive.records["999:1:42"]["state"] == "kept"
    send(controller, 4, epoch=2)
    send(controller, 5, epoch=2, active=False, finished=True)
    second = controller.archive.records["999:2:42"]
    assert second["state"] == "discarded" and Path(second["finalPath"]).exists()
    assert not Path(obs.outputs[1]).exists() and first.exists()
    send(controller, 3, active=False, seen=True, finished=True, policy=2, result=sample(fine=1))
    assert obs.calls.count("StopRecord") == 2


# 检查未知成绩、FAILED和F0拒绝样本都按自己的outputPath归档。
def test_archive_categories():
    for result, expected, policy in [(None, "review", 0), (sample(0), "discarded", 0), (sample(fine=1), "discarded", 3)]:
        obs = fixtures.FakeObs()
        controller = helper.RecordingController(obs)
        send(controller, 1, policy=policy)
        send(controller, 2, active=False, seen=True, finished=True, policy=policy, result=result)
        record = controller.archive.records["999:1:42"]
        assert record["state"] == expected and Path(record["finalPath"]).exists()


# 全部保留时失败和中途退出也留在原目录并标注结果，即使弃片方式选了直接删除。
def test_keep_all_policy():
    for result, seen, reason, label in [(sample(0), True, 0, "FAILED"), (None, False, 1, "退出"), (None, False, 2, "重试")]:
        obs = fixtures.FakeObs()
        controller = helper.RecordingController(obs)
        send(controller, 1, policy=4, discard_action=1)
        send(controller, 2, active=False, finished=True, seen=seen, policy=4, result=result, end_reason=reason, discard_action=1)
        record = controller.archive.records["999:1:42"]
        final = Path(record["finalPath"])
        assert record["state"] == "kept" and final.exists() and final.parent == Path(obs.directory.name)
        assert final.name == f"测试曲 [{label}].mkv"


# 用户在OBS里手动停了本功能的录像：按唯一临时名认出本局，用本局已知结果改名归档，不留在录制中。
def test_manual_stop_adopted():
    obs = fixtures.FakeObs()
    controller = helper.RecordingController(obs)
    send(controller, 1, policy=1)
    obs.external_stop()
    send(controller, 2, active=False, finished=True, policy=1, end_reason=1)
    record = controller.archive.records["999:1:42"]
    assert record["state"] == "discarded" and Path(record["finalPath"]).name == "测试曲 [退出].mkv"
    assert "StopRecord" not in obs.calls
    # 打歌中途被手动停止时结果未知，按名收尾进待检查，同样不留临时名。
    obs = fixtures.FakeObs()
    controller = helper.RecordingController(obs)
    send(controller, 1)
    obs.external_stop()
    send(controller, 2)
    record = controller.archive.records["999:1:42"]
    assert record["state"] == "review" and Path(record["finalPath"]).name == "测试曲 [待检查].mkv"
    assert "录制中" not in Path(record["finalPath"]).name


# 同曲两局的临时名不能相同，账本里未收尾旧局的临时名也不能被新局重用。
def test_unique_temporary_names():
    obs = fixtures.FakeObs()
    controller = helper.RecordingController(obs)
    send(controller, 1)
    first = obs.template
    controller.archive.records["999:1:42"]["outputPath"] = None
    send(controller, 2, epoch=2)
    assert obs.template != first and re.fullmatch(r"测试曲 \[录制中-[0-9a-f]{8}\]", obs.template)
    controller.shutdown()


# 构造启用重试续录的控制器：用假切分代替ffmpeg，记录每段的起止秒数。
def chain_controller(obs, clock=None):
    controller = helper.RecordingController(obs, clock=clock) if clock else helper.RecordingController(obs)
    cuts = []
    def cut(ffmpeg, source, target, start, end):
        cuts.append((Path(source).name, Path(target).name, start, end))
        Path(target).write_bytes(b"segment")
    controller.ffmpeg, controller.cutter, controller.split_async = "ffmpeg", cut, False
    return controller, cuts


# 失败后重试：同一OBS录像不停，新局接上；离开后切成两段，各按自己的结果命名归档，两段在切点处重叠。
def test_retry_chain():
    obs = fixtures.FakeObs()
    controller, cuts = chain_controller(obs)
    send(controller, 1, policy=1)
    time.sleep(0.05)
    send(controller, 2, active=False, finished=True, seen=True, policy=1, result=sample(1), end_reason=2)
    send(controller, 3, epoch=2, policy=1)
    assert obs.calls.count("StartRecord") == 1 and "StopRecord" not in obs.calls
    send(controller, 4, epoch=2, active=False, finished=True, seen=True, policy=1, result=sample(3), end_reason=1)
    assert obs.calls.count("StopRecord") == 1 and len(cuts) == 2
    first, second = controller.archive.records["999:1:42"], controller.archive.records["999:2:42"]
    assert first["state"] == "discarded" and Path(first["finalPath"]).name == "测试曲 [NOT CLEAR].mkv"
    assert second["state"] == "kept" and Path(second["finalPath"]).name == "测试曲 [GREAT].mkv"
    assert cuts[0][2] is None and cuts[1][3] is None and cuts[1][2] < cuts[0][3]
    assert not any("切分中" in path.name or "录制中" in path.name for path in Path(obs.directory.name).rglob("*"))
    # 换歌不是重试：照常停后再开，不续录。
    obs = fixtures.FakeObs()
    controller, cuts = chain_controller(obs)
    send(controller, 1)
    send(controller, 2, active=False, finished=True, end_reason=2)
    controller.process_filtered(999, 2, True, True, 43, 0, "另一首", False, 3, [0, 0, 0, 0, 0, -1, 0, 0, 0, 0, 0, -1, 0])
    assert obs.calls.count("StartRecord") == 2 and obs.calls.count("StopRecord") == 1 and not cuts
    controller.shutdown()


# 重试后没有新一局接上：超过5秒按普通结束停录，单局不切分。
def test_retry_hold_expires():
    now = [100.0]
    obs = fixtures.FakeObs()
    controller, cuts = chain_controller(obs, clock=lambda: now[0])
    send(controller, 1)
    send(controller, 2, active=False, finished=True, end_reason=2)
    assert "StopRecord" not in obs.calls
    now[0] += 6
    controller.watchdog()
    record = controller.archive.records["999:1:42"]
    assert obs.calls.count("StopRecord") == 1 and not cuts and Path(record["finalPath"]).name == "测试曲 [重试].mkv"


# 直接重录：有ffmpeg也不续录，重试时停旧录像、立刻开新录像，不切分。
def test_retry_restart_mode():
    obs = fixtures.FakeObs()
    controller, cuts = chain_controller(obs)
    send(controller, 1, policy=1, refine=2)
    send(controller, 2, active=False, finished=True, seen=True, policy=1, result=sample(1), end_reason=2, refine=2)
    assert obs.calls.count("StopRecord") == 1 and controller.retry_hold is None
    send(controller, 3, epoch=2, policy=1, refine=2)
    assert obs.calls.count("StartRecord") == 2 and controller.chain is None
    send(controller, 4, epoch=2, active=False, finished=True, seen=True, policy=1, result=sample(3), end_reason=1, refine=2)
    first, second = controller.archive.records["999:1:42"], controller.archive.records["999:2:42"]
    assert not cuts and Path(first["finalPath"]).name == "测试曲 [NOT CLEAR].mkv"
    assert Path(second["finalPath"]).name == "测试曲 [GREAT].mkv"


# 续录中用户在OBS手动停止：按头一局的唯一临时名认出整段，照样切开，未结束的一局进待检查。
def test_retry_chain_manual_stop():
    obs = fixtures.FakeObs()
    controller, cuts = chain_controller(obs)
    send(controller, 1)
    time.sleep(0.05)
    send(controller, 2, active=False, finished=True, end_reason=2)
    send(controller, 3, epoch=2)
    obs.external_stop()
    send(controller, 4, epoch=2)
    first, second = controller.archive.records["999:1:42"], controller.archive.records["999:2:42"]
    assert len(cuts) == 2 and Path(first["finalPath"]).name == "测试曲 [重试].mkv"
    assert second["state"] == "review" and Path(second["finalPath"]).name == "测试曲 [待检查].mkv"


# 精确模式：切分时按关键帧算出新局开头多出的长度并登记待精修；快速模式不登记。
def test_retry_refine_offsets():
    for refine in (True, False):
        obs = fixtures.FakeObs()
        controller, cuts = chain_controller(obs)
        controller.keyframes = lambda path, start: start - 0.4
        send(controller, 1, refine=refine)
        # 切点须大于0.3秒，快速切分起点才不会被截到0，偏移才等于0.3+0.4-默认提前0.2。
        time.sleep(0.5)
        send(controller, 2, active=False, finished=True, seen=True, result=sample(3), end_reason=2, refine=refine)
        send(controller, 3, epoch=2, refine=refine)
        send(controller, 4, epoch=2, active=False, finished=True, seen=True, result=sample(3), end_reason=1, refine=refine)
        first, second = controller.archive.records["999:1:42"], controller.archive.records["999:2:42"]
        assert "refine" not in first
        if refine:
            assert second["refine"] == {"state": "pending", "offset": 0.5} and controller.refiner.ready(second)
            assert controller.refiner.pending() == 1
        else:
            assert "refine" not in second and controller.refiner.pending() == 0


# 用真实ffmpeg生成小视频跑一次精修：开头被裁掉、时长核对通过、原子替换快速版本；录制中不开工，停录后继续。
def test_refiner_real_ffmpeg():
    import shutil, subprocess, threading
    ffmpeg = helper.find_ffmpeg()
    ffprobe = helper.find_ffprobe(ffmpeg)
    if not ffmpeg or not ffprobe:
        return
    with tempfile.TemporaryDirectory() as root:
        source = Path(root) / "测试曲 [GREAT].mkv"
        # 带音轨：音频直接拷贝时曾不随视频裁掉，必须覆盖。
        subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=30:duration=4",
                        "-f", "lavfi", "-i", "sine=frequency=440:duration=4", "-c:v", "libx264", "-g", "30",
                        "-c:a", "aac", str(source)], check=True)
        archive = AttemptArchive(Path(root) / "attempts.json")
        archive.records["1:1:1"] = {"state": "kept", "finalPath": str(source), "refine": {"state": "pending", "offset": 1.5}}
        lock = threading.RLock()
        refiner = helper.Refiner(archive, lock, lambda message: None)
        refiner.ffmpeg, refiner.ffprobe = ffmpeg, ffprobe
        refiner.set_busy(True)
        worker = threading.Thread(target=refiner.loop, daemon=True)
        worker.start()
        refiner.wake.set()
        time.sleep(0.5)
        assert archive.records["1:1:1"]["refine"]["state"] == "pending"
        refiner.set_busy(False)
        deadline = time.monotonic() + 30
        while archive.records["1:1:1"]["refine"]["state"] == "pending" and time.monotonic() < deadline:
            time.sleep(0.1)
        refiner.stop()
        record = archive.records["1:1:1"]
        assert record["refine"]["state"] == "done", record["refine"]
        length = float(helper.probe_value(ffprobe, source, "format=duration", stream=None))
        audio = float(helper.probe_value(ffprobe, source, "stream=start_time", "a:0"))
        video = float(helper.probe_value(ffprobe, source, "stream=start_time", "v:0"))
        assert abs(length - 2.5) < 0.15 and abs(audio) <= 0.05 and abs(video) <= 0.05, (length, audio, video)
        assert not list(Path(root).glob("*精修中*"))


# 人工录制、人工停止重开与断联后的未知录像绝不被本功能停止或移动。
def test_ownership_and_disconnect():
    obs = fixtures.FakeObs(active=True)
    controller = helper.RecordingController(obs)
    send(controller, 1)
    send(controller, 2, active=False, finished=True)
    assert "StartRecord" not in obs.calls and "StopRecord" not in obs.calls
    obs = fixtures.FakeObs()
    controller = helper.RecordingController(obs)
    send(controller, 1)
    obs.close()
    send(controller, 1)  # 重复快照心跳仍核对连接，不认领重连后录像。
    send(controller, 2, active=False, finished=True)
    assert "StopRecord" not in obs.calls
    assert controller.archive.records["999:1:42"]["state"] == "review"
    obs = fixtures.FakeObs()
    controller = helper.RecordingController(obs)
    send(controller, 1)
    obs.stop_generation += 1
    send(controller, 2, active=False, finished=True)
    assert "StopRecord" not in obs.calls


# 迟到/重复快照持续提供心跳，超过八秒的正常播放不能被看门狗截断。
def test_heartbeat_and_restore():
    now = [0.0]
    obs = fixtures.FakeObs()
    controller = helper.RecordingController(obs, clock=lambda: now[0])
    send(controller, 1)
    for second in range(1, 20):
        now[0] = second
        send(controller, 1)
        controller.watchdog()
    assert obs.calls.count("StartRecord") == 1 and "StopRecord" not in obs.calls
    with tempfile.TemporaryDirectory() as root:
        path = Path(root) / "attempts.json"
        archive = AttemptArchive(path)
        archive.begin((999, 1, 42), {"policy": 0}, {"directory": root, "stem": "测试"})
        restored = AttemptArchive(path)
        assert restored.records["999:1:42"]["state"] == "review"
        assert json.loads(path.read_text(encoding="utf-8"))["999:1:42"]["state"] == "review"


# 外来outputPath、丢失启动响应和封装失败保留文件与待检查记录。
def test_untrusted_paths_and_lost_response():
    obs = fixtures.FakeObs()
    controller = helper.RecordingController(obs)
    send(controller, 1, discard_action=1)
    foreign = Path(obs.directory.name) / "人工录像.mkv"
    foreign.write_bytes(b"manual")
    original = obs.request
    # 仅模拟服务端异常路径，不调用真实OBS。
    def changed_path(kind, request_data=None):
        response = original(kind, request_data)
        return {"outputPath": str(foreign)} if kind == "StopRecord" else response
    obs.request = changed_path
    send(controller, 2, active=False, finished=True, discard_action=1)
    assert foreign.read_bytes() == b"manual" and controller.archive.records["999:1:42"]["state"] == "review"
    obs = fixtures.FakeObs()
    obs.lose_start_response = True
    controller = helper.RecordingController(obs)
    send(controller, 1)
    send(controller, 2, active=False, finished=True)
    assert "StopRecord" not in obs.calls and controller.archive.records["999:1:42"]["state"] == "review"


# 延迟通知和恢复账本不补录，PID复用时新的启动代号仍允许新局。
def test_expired_and_recovered_attempts():
    obs = fixtures.FakeObs()
    controller = helper.RecordingController(obs)
    pending = [0, 0, 0, 0, 0, -1, 0, 0, 0, 0, 0, -1, 0]
    controller.process_filtered(999, 1, True, True, 42, 0, "延迟", False, 1, pending, 0)
    assert "StartRecord" not in obs.calls and controller.archive.records["999:1:42"]["state"] == "review"
    controller.process_filtered(999, 2, True, True, 42, 0, "新启动", False, 1, pending, time.time() * 1000, 7)
    assert obs.calls.count("StartRecord") == 1
    controller.shutdown()
    with tempfile.TemporaryDirectory() as root:
        recovery = Path(root) / "recovery.json"
        original = helper.RecordingController(fixtures.FakeObs(), recovery_path=recovery)
        send(original, 1)
        restored_obs = fixtures.FakeObs()
        restored = helper.RecordingController(restored_obs, recovery_path=recovery)
        # 此处只验证持久attempt，模板恢复在旧13项回归中独立覆盖。
        restored.template_backup = None
        send(restored, 2)
        assert "StartRecord" not in restored_obs.calls


# 真正经过Windows管道解析和确认返回，覆盖完整v3字段及重复终态幂等。
def test_v3_pipe(protocol="v3", naming_mode=2):
    import ctypes
    from ctypes import wintypes
    import threading
    import os
    helper.PIPE_NAME = rf"\\.\pipe\DivaObsAttemptRegression{os.getpid()}"
    obs = fixtures.FakeObs()
    controller = helper.RecordingController(obs)
    stop = threading.Event()
    server = threading.Thread(target=helper.serve_pipe, args=(controller, stop), daemon=True)
    server.start()
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.ReadFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
    kernel.WriteFile.argtypes = kernel.ReadFile.argtypes
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    # 独立命名管道只调用FakeObs，不影响用户正在运行的Helper。
    for sequence, active, ending in [(1, 1, 0), (2, 0, 1), (2, 0, 1)]:
        deadline = time.monotonic() + 3
        handle = ctypes.c_void_p(-1).value
        while time.monotonic() < deadline:
            handle = kernel.CreateFileW(helper.PIPE_NAME, 0xC0000000, 0, None, 3, 0, None)
            if handle != ctypes.c_void_p(-1).value:
                break
            time.sleep(0.01)
        assert handle != ctypes.c_void_p(-1).value
        extra = f" {naming_mode} 0" if protocol in ("v4", "v5", "v6", "v7") else ""
        if protocol in ("v5", "v6", "v7"):
            extra += " 1"
        if protocol in ("v6", "v7"):
            extra += " 0"
        policy_field = 0 if (protocol == "v7" and naming_mode != 2) else 3
        message = f"{protocol} 999 1 1 {active} 42 0 0 - {sequence} {ending} {ending} {policy_field} 1 1 5 100 0 0 0 0 12345 100 {int(time.time()*1000)} 77 0{extra}\n".encode("ascii")
        count = wintypes.DWORD()
        assert kernel.WriteFile(handle, message, len(message), ctypes.byref(count), None)
        buffer = ctypes.create_string_buffer(2048)
        assert kernel.ReadFile(handle, buffer, 2047, ctypes.byref(count), None)
        assert buffer.raw[:count.value].decode("utf-8").startswith(f"{protocol}ok {sequence} ")
        kernel.CloseHandle(handle)
    stop.set()
    handle = kernel.CreateFileW(helper.PIPE_NAME, 0xC0000000, 0, None, 3, 0, None)
    if handle != ctypes.c_void_p(-1).value:
        kernel.CloseHandle(handle)
    server.join(timeout=2)
    assert not server.is_alive()
    assert obs.calls.count("StartRecord") == obs.calls.count("StopRecord") == 1
    if naming_mode == 2:
        assert controller.archive.records["999:1:42"]["state"] == "kept"
    else:
        final = controller.archive.records["999:1:42"]["finalPath"] if protocol in ("v5", "v6", "v7") else obs.outputs[0]
        assert Path(final).stem == ("PV042-On Vocal" if naming_mode == 1 else "PV042")


# 新协议通过真实管道区分独立PV、联动PV和游戏，旧v3继续兼容。
def test_v4_modes():
    for mode in range(3):
        test_v3_pipe("v4", mode)


# v5加载阶段先用唯一临时名，真正播放后才固定曲名和实际伴奏，不重复StartRecord。
def test_loading_metadata_and_retry():
    for mode in (0, 1, 2):
        obs = fixtures.FakeObs()
        controller = helper.RecordingController(obs)
        send(controller, 1, naming_mode=mode, metadata_ready=False, title="")
        temporary = obs.template
        send(controller, 2, naming_mode=mode, metadata_ready=True, title="新曲", non_vocal=True)
        assert obs.template == temporary and obs.calls.count("StartRecord") == 1
        send(controller, 3, naming_mode=mode, metadata_ready=True, title="新曲", non_vocal=True,
             active=False, seen=mode == 2, finished=True, result=sample())
        first = Path(controller.archive.records["999:1:42"]["finalPath"])
        expected = ("新曲", "新曲-Off Vocal", "新曲 [0-FINE]")[mode]
        assert first.stem == expected and first.exists()
        # 同曲重试没加载页面也必须开始新录像，不能把上一首/上一局留在录制中。
        send(controller, 4, epoch=2, naming_mode=mode, metadata_ready=False, title="")
        send(controller, 5, epoch=2, naming_mode=mode, title="新曲", non_vocal=True)
        send(controller, 6, epoch=2, naming_mode=mode, title="新曲", non_vocal=True,
             active=False, seen=mode == 2, finished=True, result=sample())
        assert obs.calls.count("StartRecord") == obs.calls.count("StopRecord") == 2
        assert Path(controller.archive.records["999:2:42"]["finalPath"]).stem == expected + " (2)"
        assert first.exists()


# 加载中取消尚未播放的PV保守待检，游戏取消按弃片政策处理，不留悬挂录像。
def test_cancel_loading():
    for mode in (0, 2):
        obs = fixtures.FakeObs()
        controller = helper.RecordingController(obs)
        send(controller, 1, naming_mode=mode, metadata_ready=False, title="")
        send(controller, 2, naming_mode=mode, metadata_ready=False, title="", active=False,
             finished=mode == 2, end_reason=1)
        assert obs.calls.count("StopRecord") == 1
        assert controller.archive.records["999:1:42"]["state"] == ("review" if mode == 0 else "discarded")


# PV播放中按方向键跳到下一首：上一首没播完也照常保留，按曲名命名，不进待检查。
def test_pv_skip_kept():
    for mode in (0, 1):
        obs = fixtures.FakeObs()
        controller = helper.RecordingController(obs)
        send(controller, 1, naming_mode=mode, title="上一首", non_vocal=False)
        send(controller, 2, epoch=2, naming_mode=mode, title="下一首", non_vocal=False)
        record = controller.archive.records["999:1:42"]
        assert record["state"] == "kept" and Path(record["finalPath"]).stem == ("上一首", "上一首-On Vocal")[mode]
        assert obs.calls.count("StartRecord") == 2


# 所有v5/v6/v7模式均经真正Windows管道解码，兼容性回归继续独立运行v3/v4。
def test_v5_modes():
    for protocol in ("v5", "v6", "v7"):
        for mode in range(3):
            test_v3_pipe(protocol, mode)


# PV 三种保留策略：0=全部保留、1=仅手动退出弃片（切歌保留）、2=仅播完整首保留（任何中断弃片）。
def test_pv_retention_policies():
    # 策略矩阵
    assert pv_disposition(0, True, False, 1, True) == "keep"
    assert pv_disposition(0, False, False, 0, True) == "keep"
    assert pv_disposition(0, True, False, 1, False) == "review"
    assert pv_disposition(1, True, True, 0, True) == "keep"
    assert pv_disposition(1, True, False, 2, True) == "keep"
    assert pv_disposition(1, True, False, 1, True) == "discard"
    assert pv_disposition(1, True, False, 1, False) == "discard"
    assert pv_disposition(1, True, False, 2, False) == "review"
    assert pv_disposition(1, False, False, 1, True) == "review"
    assert pv_disposition(2, True, True, 0, True) == "keep"
    assert pv_disposition(2, True, False, 2, True) == "discard"
    assert pv_disposition(2, True, False, 1, True) == "discard"
    assert pv_disposition(2, True, False, 2, False) == "discard"
    assert pv_disposition(2, False, False, 0, True) == "review"
    assert pv_disposition(3, True, True, 0, True) == "review"

    # 策略1：手动退出进弃片（含联动Vocal后缀），列表切歌照常保留。
    for mode, expected_stem in [(0, "测试曲 [退出]"), (1, "测试曲-On Vocal [退出]")]:
        obs = fixtures.FakeObs()
        controller = helper.RecordingController(obs)
        send(controller, 1, policy=1, naming_mode=mode, non_vocal=False)
        send(controller, 2, active=False, finished=True, seen=False, policy=1, end_reason=1, naming_mode=mode, non_vocal=False)
        record = controller.archive.records["999:1:42"]
        final = Path(record["finalPath"])
        assert record["state"] == "discarded" and final.parent.name == "OBS弃片" and final.stem == expected_stem and final.exists()

    obs = fixtures.FakeObs()
    controller = helper.RecordingController(obs)
    send(controller, 1, policy=1, naming_mode=1, non_vocal=True)
    send(controller, 2, active=False, finished=True, seen=False, policy=1, end_reason=2, naming_mode=1, non_vocal=True)
    record = controller.archive.records["999:1:42"]
    assert record["state"] == "kept" and Path(record["finalPath"]).stem == "测试曲-Off Vocal"

    # 策略2：切歌与退出都弃片（支持直接删除），播完整首则保留；异常未完仍进待检查不被删除。
    obs = fixtures.FakeObs()
    controller = helper.RecordingController(obs)
    send(controller, 1, policy=2, naming_mode=0)
    send(controller, 2, active=False, finished=True, seen=False, policy=2, end_reason=2, naming_mode=0)
    record = controller.archive.records["999:1:42"]
    assert record["state"] == "discarded" and Path(record["finalPath"]).parent.name == "OBS弃片" and Path(record["finalPath"]).stem == "测试曲 [切歌]"

    obs = fixtures.FakeObs()
    controller = helper.RecordingController(obs)
    send(controller, 1, policy=2, naming_mode=0, discard_action=1)
    send(controller, 2, active=False, finished=True, seen=False, policy=2, end_reason=1, naming_mode=0, discard_action=1)
    record = controller.archive.records["999:1:42"]
    assert record["state"] == "deleted" and not Path(record["deletedPath"]).exists()

    obs = fixtures.FakeObs()
    controller = helper.RecordingController(obs)
    send(controller, 1, policy=2, naming_mode=0, discard_action=1)
    send(controller, 2, active=False, finished=True, seen=True, policy=2, end_reason=0, naming_mode=0, discard_action=1)
    record = controller.archive.records["999:1:42"]
    assert record["state"] == "kept" and Path(record["finalPath"]).stem == "测试曲" and Path(record["finalPath"]).exists()

    # 策略2下录制中途在OBS被外部手动停止（未正常finished）：保守进待检查，不能删除。
    obs = fixtures.FakeObs()
    controller = helper.RecordingController(obs)
    send(controller, 1, policy=2, naming_mode=0, discard_action=1)
    obs.external_stop()
    send(controller, 2, policy=2, naming_mode=0, discard_action=1)
    record = controller.archive.records["999:1:42"]
    assert record["state"] == "review" and Path(record["finalPath"]).parent.name == "OBS待检查" and Path(record["finalPath"]).exists()


# v7 真实管道端到端验证 PV 策略（策略1手动退出弃片）与旧协议向后兼容。
def test_v7_pv_pipe_discard():
    import ctypes
    from ctypes import wintypes
    import threading
    import os
    helper.PIPE_NAME = rf"\\.\pipe\DivaObsV7PvRegression{os.getpid()}"
    obs = fixtures.FakeObs()
    controller = helper.RecordingController(obs)
    stop = threading.Event()
    server = threading.Thread(target=helper.serve_pipe, args=(controller, stop), daemon=True)
    server.start()
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.ReadFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
    kernel.WriteFile.argtypes = kernel.ReadFile.argtypes
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    for sequence, active, finished, end_reason in [(1, 1, 0, 0), (2, 0, 1, 1)]:
        deadline = time.monotonic() + 3
        handle = ctypes.c_void_p(-1).value
        while time.monotonic() < deadline:
            handle = kernel.CreateFileW(helper.PIPE_NAME, 0xC0000000, 0, None, 3, 0, None)
            if handle != ctypes.c_void_p(-1).value:
                break
            time.sleep(0.01)
        assert handle != ctypes.c_void_p(-1).value
        message = f"v7 999 1 1 {active} 42 0 0 - {sequence} 0 {finished} 1 {2 if finished else 0} 0 -1 0 0 0 0 0 -1 0 {int(time.time()*1000)} 77 0 0 {end_reason} 1 0\n".encode("ascii")
        count = wintypes.DWORD()
        assert kernel.WriteFile(handle, message, len(message), ctypes.byref(count), None)
        buffer = ctypes.create_string_buffer(2048)
        assert kernel.ReadFile(handle, buffer, 2047, ctypes.byref(count), None)
        assert buffer.raw[:count.value].decode("utf-8").startswith(f"v7ok {sequence} ")
        kernel.CloseHandle(handle)
    stop.set()
    handle = kernel.CreateFileW(helper.PIPE_NAME, 0xC0000000, 0, None, 3, 0, None)
    if handle != ctypes.c_void_p(-1).value:
        kernel.CloseHandle(handle)
    server.join(timeout=2)
    assert not server.is_alive()
    record = controller.archive.records["999:1:42"]
    assert record["state"] == "discarded" and Path(record["finalPath"]).name == "PV042 [退出].mkv"


# 冻结结果决定文件后缀，结果页重试不能覆盖PERFECT，未知结果不能冒充通关。
def test_result_filenames():
    cases = [(sample(1), True, 1, "NOT CLEAR"), (sample(3), True, 1, "GREAT"), (sample(2), True, 1, "STANDARD"), (sample(4), True, 1, "EXCELLENT"),
             (sample(fine=1), True, 2, "PERFECT"), (sample(), True, 1, "0-FINE"), (sample(0), True, 0, "FAILED"),
             (None, False, 1, "退出"), (None, False, 2, "重试"), (None, True, 0, "待检查")]
    for result, seen, reason, label in cases:
        obs = fixtures.FakeObs()
        controller = helper.RecordingController(obs)
        send(controller, 1)
        # 录制中临时名为曲名加8位十六进制，保证按名收尾时只对应这一局。
        assert re.fullmatch(r"测试曲 \[录制中-[0-9a-f]{8}\]", obs.template)
        send(controller, 2, active=False, finished=True, seen=seen, result=result, end_reason=reason)
        record = controller.archive.records["999:1:42"]
        assert Path(record["finalPath"]).name == f"测试曲 [{label}].mkv"
        assert record["outcome"] == label


# 正式名字遇到现有文件才编号，不覆盖人工成片；移走后可重新使用原名。
def test_final_name_collisions():
    obs = fixtures.FakeObs()
    controller = helper.RecordingController(obs)
    occupied = Path(obs.directory.name) / "测试曲 [PERFECT].mp4"
    occupied.write_bytes(b"manual")
    send(controller, 1)
    send(controller, 2, active=False, seen=True, finished=True, result=sample(fine=1))
    record = controller.archive.records["999:1:42"]
    assert Path(record["finalPath"]).stem == "测试曲 [PERFECT] (2)" and occupied.read_bytes() == b"manual"
    occupied.unlink()
    send(controller, 3, epoch=2)
    send(controller, 4, epoch=2, active=False, seen=True, finished=True, result=sample(fine=1))
    assert Path(controller.archive.records["999:2:42"]["finalPath"]).stem == "测试曲 [PERFECT]"


# 直接删除弃片时显示真实曲名而非临时文件名；游戏退出超时或新游戏进程接入后清除上一轮残留状态。
def test_status_reset_and_clean_delete_text():
    now = [100.0]
    obs = fixtures.FakeObs()
    controller = helper.RecordingController(obs, clock=lambda: now[0])
    send(controller, 1, discard_action=1)
    send(controller, 2, active=False, finished=True, seen=True, result=sample(0), discard_action=1)
    assert "已直接删除弃片：测试曲" in controller.status and "录制中-" not in controller.status
    # 模拟重开的新游戏进程在待命状态下首次发来心跳，不能带上一局残留的删除提示。
    pending = [0, 0, 0, 0, 0, -1, 0, 0, 0, 0, 0, -1, 0]
    reply = controller.process_filtered(1001, 1, True, False, -1, 0, "", False, 1, pending, launch_id=88)
    assert reply == "Helper 已连接；待命中" and "删除" not in controller.status
    # 旧游戏心跳超时后看门狗也重置为等待连接。
    now[0] += 9.0
    controller.watchdog()
    assert controller.status == "Helper 就绪；等待游戏连接"


# 游戏进程退出后（即使未满8秒心跳超时）立即自动停止本功能正在进行的OBS录制。
def test_watchdog_stops_immediately_on_game_exit():
    now = [100.0]
    dead = [False]
    obs = fixtures.FakeObs()
    controller = helper.RecordingController(obs, clock=lambda: now[0])
    controller.pid_exited = lambda pid: dead[0]
    send(controller, 1)
    controller.watchdog()
    assert "StopRecord" not in obs.calls
    dead[0] = True
    controller.watchdog()
    assert obs.calls.count("StopRecord") == 1 and controller.owner is None and controller.status == "Helper 就绪；等待游戏连接"


# 用中文输出测试结果，失败保持具体断言栈，便于定位安全边界。
def main():
    for stream in (fixtures.sys.stdout, fixtures.sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    tests = [test_policies, test_direct_delete_safety, test_result_retry_and_abort, test_archive_categories,
             test_ownership_and_disconnect, test_heartbeat_and_restore, test_untrusted_paths_and_lost_response,
             test_expired_and_recovered_attempts, test_v3_pipe, test_v4_modes, test_result_filenames, test_final_name_collisions,
             test_loading_metadata_and_retry, test_cancel_loading, test_pv_skip_kept, test_v5_modes, test_pv_retention_policies, test_v7_pv_pipe_discard, test_keep_all_policy, test_manual_stop_adopted, test_unique_temporary_names,
             test_status_reset_and_clean_delete_text, test_watchdog_stops_immediately_on_game_exit,
             test_retry_chain, test_retry_hold_expires, test_retry_chain_manual_stop, test_retry_restart_mode,
             test_retry_refine_offsets, test_refiner_real_ffmpeg]
    for test in tests:
        test()
    print(f"成绩筛选回归通过：{len(tests)}组；包含真实临时文件，未操作真实OBS或游戏。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
