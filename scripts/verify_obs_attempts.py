"""真实OBS短片验证成绩筛选接口；成绩仅为隔离样本，不读取或写入游戏成绩。"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import sys
import time


# 创建只属于本次接口实验的短片，校验真实outputPath与归档结果后恢复模板。
def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    # 私有连接配置参数，不打印密码或复制到公开产物。
    parser.add_argument("--config", required=True, type=Path, help="本机助手私有JSON配置")
    # 输出结果文件参数：本次验证报告与独立恢复账本保存在新目录。
    parser.add_argument("--output", required=True, type=Path, help="尚不存在的报告目录")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    spec = importlib.util.spec_from_file_location("obs_helper", Path(__file__).resolve().parents[1] / "tools/obs_helper.py")
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    client = helper.ObsClient(*helper.load_settings(args.config))
    controller = helper.RecordingController(client, recovery_path=args.output / "recovery.json")
    try:
        if client.request("GetRecordStatus").get("outputActive"):
            raise RuntimeError("OBS已有录像，测试未接管现有录制")
        original = client.request("GetProfileParameter", {"parameterCategory": "Output", "parameterName": "FilenameFormatting"}).get("parameterValue")
        cases = [("通关保留", 1, 3, 10, "kept"), ("失败弃片", 0, 0, 0, "discarded"),
                 ("全连保留", 2, 5, 1, "kept"), ("零FINE拒绝", 3, 5, 1, "discarded"), ("零FINE保留", 3, 5, 0, "kept")]
        sequence = 0
        for index, (label, policy, grade, fine, expected) in enumerate(cases, 1):
            epoch = int(time.time() * 1000000)
            title = f"接口验证-{time.strftime('%Y%m%d-%H%M%S')}-{label}"
            sequence += 1
            pending = [0, 0, policy, 0, 0, -1, 0, 0, 0, 0, 0, -1, 0]
            controller.process_filtered(os.getpid(), epoch, True, True, 42, 0, title, False, sequence, pending)
            if controller.owner is None:
                raise RuntimeError("测试录制未成功认领")
            # 上一组刚停就开本组，正是游戏重试的停后立开；立即一次心跳核对归属没有被启动/停止过渡误判丢失。
            sequence += 1
            controller.process_filtered(os.getpid(), epoch, True, True, 42, 0, title, False, sequence, pending)
            if controller.owner is None:
                raise RuntimeError("停后立开的心跳丢失了录制归属")
            time.sleep(1.1)
            sequence += 1
            result = [1, 1, policy, 0, 1, grade, 100, fine, 0, 0, 0, 12345, 100 + fine]
            controller.process_filtered(os.getpid(), epoch, True, False, 42, 0, title, False, sequence, result)
            record = controller.archive.records[f"{os.getpid()}:{epoch}:42"]
            final = Path(record.get("finalPath", ""))
            if record["state"] != expected or not final.is_file() or final.stat().st_size == 0:
                raise RuntimeError(f"第{index}组实际文件归档与预期不符")
            print(f"真实短片验证通过：{label}，文件非空，处理结果符合预期")
        restored = client.request("GetProfileParameter", {"parameterCategory": "Output", "parameterName": "FilenameFormatting"}).get("parameterValue")
        if restored != original:
            raise RuntimeError("OBS原文件名模板未恢复")
        report = {"结果": "通过", "口径": "真实OBS接口短片+隔离成绩样本；不是游戏通关/FC/F0实机证明", "尝试": controller.archive.records}
        (args.output / "validation.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print("真实OBS五组短片、outputPath安全归档与原模板恢复通过；游戏成绩仍需实机确认。")
        return 0
    except Exception as error:
        print("真实OBS筛选验证未通过：" + (str(error) if isinstance(error, RuntimeError) else "请检查报告目录中的账本"))
        return 1
    finally:
        controller.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
