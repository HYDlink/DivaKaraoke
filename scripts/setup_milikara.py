#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""安装独立工作台环境，复用已冻结的 GPU 二进制，不修改旧环境。"""
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "artifacts/milikara"


# 源文件和目标文件参数：仅不可变的大型二进制使用硬链接，其余均独立复制。
def copy_dependency(source: str, target: str) -> str:
    """复用本机 GPU 库节省空间，不共享 Python 源码或配置。"""
    if Path(source).suffix.lower() in {".dll", ".pyd", ".lib"}:
        try:
            os.link(source, target)
            return target
        except OSError:
            pass
    return shutil.copy2(source, target)


def main() -> int:
    """创建环境、安装锁定兼容依赖，全部安装输出保存在中文提示指定的日志。"""
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    WORK.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["UV_CACHE_DIR"] = str(WORK / "uv-cache")
    python = WORK / "venv/Scripts/python.exe"
    log_path = WORK / "setup.log"
    try:
        with log_path.open("ab") as log:
            if not python.exists():
                subprocess.run(["uv", "venv", "--python", str(ROOT / "artifacts/audio-character-timing/gpu-venv/Scripts/python.exe"),
                                str(WORK / "venv")], env=env, stdout=log, stderr=log, check=True)
            old = ROOT / "artifacts/audio-character-timing/gpu-venv/Lib/site-packages"
            new = WORK / "venv/Lib/site-packages"
            for name in ("torch", "functorch", "torchgen", "torch-2.8.0+cu126.dist-info"):
                if not (new / name).exists():
                    shutil.copytree(old / name, new / name, copy_function=copy_dependency,
                                    ignore=shutil.ignore_patterns("__pycache__"))
            subprocess.run(["uv", "pip", "install", "--python", str(python),
                            str(ROOT / "artifacts/research-repos/MiliKara") + "[ml]"],
                           env=env, stdout=log, stderr=log, check=True)
        with (WORK / "requirements-lock.txt").open("wb") as stream:
            subprocess.run(["uv", "pip", "freeze", "--python", str(python)], env=env, stdout=stream, stderr=subprocess.DEVNULL, check=True)
        print("独立环境安装完成；旧环境和模型保持。安装日志：" + str(log_path))
        return 0
    except Exception:
        print("环境安装未完成，请检查日志：" + str(log_path), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
