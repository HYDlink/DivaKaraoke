#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""完整回收、统一构建、生产验证后备份部署，默认保留用户现有A/B选择。"""
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

from export_milikara import convert
from milikara_bridge import ROOT, WORK, digest, export, read, save

MSBUILD = Path("C:/Program Files/Microsoft Visual Studio/2022/Enterprise/MSBuild/Current/Bin/MSBuild.exe")


# 命令与中文阶段参数：子进程输出完整写入独立日志。
def run(command: list[str], stage: str, log_name: str) -> None:
    """检查进程退出码，失败时不继续部署。"""
    print(stage + "……", flush=True)
    log = WORK / log_name
    with log.open("wb") as stream:
        status = subprocess.run(command, cwd=ROOT, stdout=stream, stderr=stream)
    if status.returncode:
        raise RuntimeError(stage + "失败，日志：" + str(log))


def main() -> int:
    """提供从网页返回游戏的单次同步入口，服务中不修改项目文件。"""
    from export_lyrics import ChineseArgumentParser
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = ChineseArgumentParser(description="回收原版工作台并验证部署")
    # 歌曲编号参数：可选择首批代表曲，默认 Dear。
    parser.add_argument("--pv", type=int, nargs="+", choices=[45, 809, 261, 249], default=[45], help="需要回收的歌曲编号")
    # 候选参数：完成构建与生产校验，但不写游戏目录。
    parser.add_argument("--candidate-only", action="store_true", help="只生成已验证候选")
    args = parser.parse_args()
    try:
        cache = WORK / "candidate/cache"
        for pv in args.pv:
            snapshot = Path(export(pv)["snapshot"])
            convert(pv, snapshot, cache)
        build = str(WORK / "build") + "\\"
        run([str(MSBUILD), str(ROOT / "Source/MMFreeLyrics.sln"), "/nologo", "/p:Configuration=Release", "/p:Platform=x64",
             "/p:OutDir=" + build, "/p:IntDir=" + build + "obj\\", "/v:minimal"], "统一构建正式模组", "build.log")
        run([str(MSBUILD), str(ROOT / "tools/lyric_playlist_regression.vcxproj"), "/nologo", "/p:Configuration=Release",
             "/p:Platform=x64", "/v:minimal"], "构建生产验证宿主", "production-build.log")
        validation_cache = WORK / "validation-cache"
        validation_cache.mkdir(exist_ok=True)
        for path in cache.iterdir():
            if path.is_file():
                shutil.copy2(path, validation_cache / path.name)
        # 保留一个真实多人歌手回归，四首候选没有多人旁路时也验证生命周期。
        for suffix in (".srt", ".singers.tsv"):
            path = ROOT / ("artifacts/v3-library/export/cache/PV041" + suffix)
            shutil.copy2(path, validation_cache / path.name)
        run([str(ROOT / "artifacts/lyric-playlist-build/lyric_playlist_regression.exe"), str(validation_cache),
             "--display-audit", str(WORK / "display-audit.tsv")], "核验实际生产加载、来源反例和显示曲线", "production-validation.log")
        harness = ROOT / "artifacts/dll-load-harness/dll_load_harness.exe"
        if not harness.exists():
            raise RuntimeError("缺少既有独立DLL装载宿主，不跳过此项检查")
        run([str(harness), str(WORK / "build/MMFreeLyrics.dll")], "独立装载正式DLL", "dll-load.log")
        save(WORK / "production-validation.json", {"cache": str(cache), "files": {p.name: digest(p) for p in cache.glob("*.timing.tsv")},
                                                   "dll_sha256": digest(WORK / "build/MMFreeLyrics.dll"), "production_verified": True})
        if not args.candidate_only:
            run([shutil.which("pwsh") or "powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ROOT / "tools/deploy_milikara.ps1")],
                "备份、直接部署并核对SHA", "deployment.log")
            deployment = read(WORK / "deployment.json")
            with zipfile.ZipFile(deployment["zip"]) as archive:
                if archive.testzip() is not None:
                    raise RuntimeError("部署包CRC核验失败")
            checked = []
            for record in deployment["files"]:
                if digest(Path(record["target"])) != record["hash"].lower():
                    raise RuntimeError("独立部署复核失败")
                checked.append(record["relative"])
            save(WORK / "deployment-independent-verification.json", {"checked": checked, "zip_crc_verified": True,
                                                                     "dll_sha256": digest(WORK / "build/MMFreeLyrics.dll"), "game_verified": False})
        from summarize_milikara import summarize
        summarize()
        print("回收与生产校验完成；实际听感及游戏效果仍需验收。", flush=True)
        return 0
    except Exception as error:
        print("同步未完成：" + str(error), file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
