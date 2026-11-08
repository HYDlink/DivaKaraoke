#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""通过原版公开接口连接 DIVA 缓存与 MiliKara；项目和人工记录独立保留。"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import webbrowser

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "artifacts/milikara"
UPSTREAM = ROOT / "artifacts/research-repos/MiliKara"
REVISION = "cf4c55b35d24edf925f85152508a11a3e49cd49c"
BASE = "http://127.0.0.1:8766"
CACHE = ROOT / "artifacts/furigana-repair-20261025/final-verified/export/cache"


# 路径参数：仅计算输入文件的内容身份，不写入旧环境或缓存。
def digest(path: Path) -> str:
    """按块计算 SHA-256，避免把整曲音频全部驻留内存。"""
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


# 路径参数为 UTF-8 JSON 输入。
def read(path: Path) -> dict:
    """读取桥接清单或现有缓存。"""
    return json.loads(path.read_text(encoding="utf-8-sig"))


# 输出路径参数：桥接状态与完整快照，采用原子替换防止中断损坏。
def save(path: Path, data: dict) -> None:
    """以 UTF-8 保存可恢复状态，旧导出由独立时间目录保留。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


# 文本参数：DIVA 使用 UTF-16 索引，上游使用 Python 字符索引。
def utf16_offsets(text: str) -> list[int]:
    """建立包含末端的双向字符边界表，拒绝在代理对内部切分。"""
    offsets = [0]
    for char in text:
        offsets.append(offsets[-1] + len(char.encode("utf-16-le")) // 2)
    return offsets


# 接口路径、请求数据、HTTP 方法、返回类型和可选上传文件参数。
def api(path: str, data=None, method: str | None = None, raw: bool = False,
        file: Path | None = None, role: str | None = None):
    """仅访问固定本机服务；完整错误写入异常，不向外部服务上传。"""
    headers = {}
    payload = None
    if file is not None:
        boundary = uuid.uuid4().hex
        prefix = f'--{boundary}\r\nContent-Disposition: form-data; name="role"\r\n\r\n{role}\r\n' if role else ""
        prefix += f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{file.name}"\r\nContent-Type: application/octet-stream\r\n\r\n'
        payload = prefix.encode("utf-8") + file.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
    elif data is not None:
        payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(BASE + path, data=payload, method=method or ("POST" if payload else "GET"), headers=headers)
    # 本机请求不经过用户代理，避免音频意外发往代理服务器。
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=180) as response:
            content = response.read()
        return content if raw else json.loads(content)
    except urllib.error.HTTPError as error:
        raise RuntimeError("本机接口拒绝请求：" + error.read().decode("utf-8", errors="replace")) from error


def check_upstream() -> None:
    """核对上游固定提交与零源码修改，防止环境静默漂移。"""
    head = subprocess.check_output(["git", "-C", str(UPSTREAM), "rev-parse", "HEAD"], text=True).strip()
    changes = subprocess.check_output(["git", "-C", str(UPSTREAM), "status", "--porcelain"], text=True).strip()
    if head != REVISION or changes:
        raise ValueError("上游提交或源码状态变化，需先进行兼容核查。")


# 是否打开浏览器参数：启动日志进入隔离目录，控制台只输出中文状态。
def serve(open_browser: bool = False) -> dict:
    """启动原版服务并验证本轮服务归属，复用已有单实例。"""
    check_upstream()
    marker = WORK / "server.json"
    try:
        info = api("/api/info")
    except (OSError, RuntimeError):
        info = None
    if info is not None:
        if not marker.exists() or read(marker).get("workspace") != str(WORK.resolve()):
            raise ValueError("端口已被其它服务占用，不向未知工作区导入。")
    else:
        env = os.environ.copy()
        env.update(KARA_ALIGN_HOME=str(WORK / "home"), KARA_ALIGN_MODELS=str(WORK / "models"),
                   HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONUTF8="1")
        with (WORK / "server.log").open("ab") as log:
            process = subprocess.Popen([str(WORK / "venv/Scripts/milikara.exe"), "serve",
                                        "--host", "127.0.0.1", "--port", "8766", "--root", str(WORK / "projects")],
                                       env=env, stdout=log, stderr=log, cwd=ROOT,
                                       creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        for _ in range(60):
            if process.poll() is not None:
                raise RuntimeError("原版服务启动失败，请查看隔离目录中的服务日志。")
            try:
                info = api("/api/info")
                break
            except (OSError, RuntimeError):
                time.sleep(0.5)
        if info is None:
            raise RuntimeError("原版服务启动超时。")
        save(marker, {"pid": process.pid, "workspace": str(WORK.resolve()), "base": BASE, "upstream": REVISION})
    save(WORK / "api-info.json", info)
    print("原版工作台已启动：" + BASE, flush=True)
    if open_browser:
        webbrowser.open(BASE)
    return info


# 歌曲编号、缓存目录和独立输出目录参数，不覆盖既有歌曲缓存。
def prepare(pv: int, cache: Path, directory: Path) -> dict:
    """将可信来源读音转换为固定 ID 的 prepared 文档并保存完整消费映射。"""
    import build_character_timeline as readings
    prefix = f"PV{pv:03d}"
    timeline = read(cache / (prefix + ".json"))
    rows = readings.read_srt_binding(cache / (prefix + ".json"), timeline)
    audit = read(cache / (prefix + ".ruby.audit.json"))
    indexed = {r["runtime_index"]: r for r in audit["rows"] if r.get("runtime_index")}
    inputs = {str((cache / (prefix + suffix)).resolve()): digest(cache / (prefix + suffix))
              for suffix in (".json", ".srt", ".ruby.tsv", ".ruby.audit.json")}
    lines, mapping, unresolved = [], [], []
    for index, row in enumerate(rows, 1):
        source = indexed[index]
        boundaries = utf16_offsets(row["text"])
        line_id = f"D{pv:04d}L{index:04d}"
        segments, maps, consumed = [], [], []
        if source["japanese"] != row["text"]:
            raise ValueError("来源正文与最终 SRT 不一致，拒绝按文本猜测行身份。")
        complete = source.get("alignment", {}).get("status") == "aligned" and not source.get("reference_spans")
        # 提前验证整行可消费性；英语等未知唱法保留原文与审计，不中断其它行。
        reason = "缺少完整可信唱法"
        if complete:
            try:
                checked = []
                for segment in source["alignment"]["segments"]:
                    choice = readings.unique_reading_choice(segment)
                    if choice["source_fragment"]:
                        checked.extend(readings.segment_units(segment, choice))
                expected = "".join(re.findall("[a-z']+", source["romaji"].lower()))
                if not checked or "".join(u["roman"] for u in checked) != expected:
                    raise ValueError("来源读音未被完整消费")
                if "".join(s["text"] for s in source["alignment"]["segments"]) != row["text"]:
                    raise ValueError("来源分组未完整覆盖正文，保留原文待修订")
            except (ValueError, KeyError) as error:
                complete, reason = False, str(error)
        if complete:
            for number, segment in enumerate(source["alignment"]["segments"], 1):
                choice = readings.unique_reading_choice(segment)
                units = readings.segment_units(segment, choice) if choice["source_fragment"] else []
                sid = f"{line_id}S{number:03d}"
                converted = [{"id": f"{sid}U{n:03d}", "reading": u["kana"], "surface": "",
                              "flags": ["sokuon"] if u["kana"] == "っ" else ["hatsuon"] if u["kana"] == "ん" else []}
                             for n, u in enumerate(units, 1)]
                segments.append({"id": sid, "surface": segment["text"], "reading": "".join(u["kana"] for u in units) or None,
                                 "lang": "ja", "units": converted, "reading_source": "import", "confirmed": True,
                                 "note": "来自 DIVA 已审计唱法，禁止默认词典覆盖"})
                start, end = segment["start"], segment["start"] + segment["length"]
                if start not in boundaries or end not in boundaries:
                    raise ValueError("来源跨度切开了 UTF-16 代理对。")
                maps.append({"segment_id": sid, "utf16_start": start, "utf16_end": end,
                             "python_start": boundaries.index(start), "python_end": boundaries.index(end),
                             "source_choice": choice, "source_units": units, "unit_ids": [u["id"] for u in converted]})
                consumed.extend(units)
            if "".join(s["surface"] for s in segments) != row["text"]:
                raise ValueError("来源分组无法无损覆盖正文。")
            expected = "".join(re.findall("[a-z']+", source["romaji"].lower()))
            if not consumed or "".join(u["roman"] for u in consumed) != expected:
                raise ValueError("来源读音未被完整消费。")
        else:
            # 不把阅读参考送进默认词典后伪装成来源确认；保留正文供人工处理。
            segments = [{"id": line_id + "S001", "surface": row["text"], "confirmed": True,
                         "reading": None, "units": [], "reading_source": "none", "note": reason + "；待处理，不自动对齐"}]
            unresolved.append({"line": index, "reason": reason})
        lines.append({"id": line_id, "text": row["text"], "segments": segments, "sing": complete,
                      "imported_start_ms": row["start_ms"], "imported_end_ms": row["end_ms"],
                      "source": {"origin": "upload", "raw_index": index - 1, "raw_text": row["text"]}})
        mapping.append({"runtime_line": index, "lyric_id": row["lyric_id"], "line_id": line_id,
                        "text": row["text"], "utf16_offsets": boundaries, "segments": maps,
                        "source_audit": source, "display_start_ms": row["start_ms"], "display_end_ms": row["end_ms"]})
    prepared = {"format": "kara-align/prepared", "version": 1, "language": "ja", "lines": lines}
    save(directory / "prepared.json", prepared)
    return {"schema": 1, "pv_id": pv, "upstream": REVISION, "inputs": inputs, "lines": mapping,
            "unresolved_lines": unresolved, "prepared_sha256": digest(directory / "prepared.json"),
            "audio_origin_ms": 0, "audio": {}, "phase": "已准备"}


# 歌曲编号、缓存目录参数：重复导入先校验来源身份，保留人工项目。
def import_song(pv: int, cache: Path) -> dict:
    """通过公开接口幂等导入正文、读音与三音轨，每一步保存恢复状态。"""
    check_upstream()
    directory = WORK / "bridge" / f"PV{pv:03d}"
    state_path = directory / "bridge.json"
    if state_path.exists():
        state = read(state_path)
        if any(digest(Path(p)) != h for p, h in state["inputs"].items()):
            raise ValueError("来源变化，与人工项目冲突；请建立新修订后导入。")
    else:
        directory.mkdir(parents=True, exist_ok=True)
        state = prepare(pv, cache, directory)
        save(state_path, state)
    if not state.get("project_id"):
        created = api("/api/projects", {"name": f"DIVA PV{pv:03d}", "mode": "lrc"})
        state["project_id"] = created["project"]["id"]
        save(state_path, state)
    base = "/api/projects/" + state["project_id"]
    if not state.get("lyrics_applied"):
        preview = api(base + "/lyrics/parse", {"text": (directory / "prepared.json").read_text(encoding="utf-8"),
                                                "origin": "upload", "filename": "prepared.json"})
        if preview.get("error"):
            raise ValueError("歌词导入失败：" + preview["error"])
        applied = api(base + "/lyrics/apply", {"preview_id": preview["preview_id"]})
        expected = read(directory / "prepared.json")["lines"]
        actual = applied["project"]["lyrics"]["lines"]
        for before, after in zip(expected, actual, strict=True):
            for key in ("id", "text", "segments", "imported_start_ms", "imported_end_ms"):
                if key == "segments":
                    same = [(s["id"], s["surface"], s.get("reading"), s.get("units", [])) for s in before[key]] == [(s["id"], s["surface"], s["reading"], s["units"]) for s in after[key]]
                else:
                    same = before[key] == after[key]
                if not same:
                    raise ValueError("上游准备过程改变了输入分组或行锚，停止后续处理。")
        state["lyrics_applied"] = True
        save(state_path, state)
    manifest = read(ROOT / f"artifacts/audio-plan-b/songs/PV{pv:03d}/input-manifest.json")
    source = next(Path(p) for p in manifest["inputs"] if p.lower().endswith(".ogg"))
    if digest(source) != manifest["inputs"][str(source)]:
        raise ValueError("原始音频哈希与既有审计不一致。")
    original = directory / "original.flac"
    if not original.exists():
        # 复用本项目原声道布局；所有声道等比例合成，不裁切或移动时间原点。
        probe = json.loads(subprocess.check_output(["ffprobe", "-v", "quiet", "-show_streams", "-of", "json", str(source)]))
        count = probe["streams"][0]["channels"]
        expression = "+".join(f"{1 / count:.10f}*c{i}" for i in range(count))
        subprocess.run(["ffmpeg", "-v", "quiet", "-i", str(source), "-af", "pan=mono|c0=" + expression,
                        "-ar", "16000", str(original)], check=True)
    tracks = {"original": original}
    if manifest.get("input_mode", "native") == "native":
        tracks.update(vocals=Path(manifest["full_audio"]["vocal"]),
                      instrumental=Path(manifest["full_audio"]["accompaniment"]))
    state["audio_source"] = {"path": str(source), "sha256": digest(source), "origin_ms": 0,
                             "identity": manifest.get("voice_identity"), "original_mix": "全部源声道等权合成"}
    for role, path in tracks.items():
        h = digest(path)
        if role in state["audio"]:
            if state["audio"][role]["sha256"] != h:
                raise ValueError("已有音轨发生变化，不覆盖人工项目。")
            continue
        view = api(base + "/audio", file=path, role=role)
        state["audio"][role] = {"path": str(path.resolve()), "sha256": h, "origin_ms": 0,
                                 "view": view["view"]["audio"][role], "sync_report": view.get("sync_report")}
        save(state_path, state)
        print({"original": "原曲", "vocals": "人声", "instrumental": "伴奏"}[role] + "已导入", flush=True)
    lock = read(ROOT / "artifacts/audio-character-timing/models/model-lock.json")
    if not state.get("config_applied"):
        api(base, {"config": {"model_id": lock["snapshot"], "model_revision": lock["revision"],
                               "audio_role": "vocals" if "vocals" in tracks else "original", "device": "auto"}}, method="PATCH")
        state["config_applied"] = True
    state["phase"] = "已导入"
    save(state_path, state)
    print(f"歌曲 PV{pv:03d} 已接入原版工作台，共 {len(state['lines'])} 行。", flush=True)
    return state


# 歌曲编号、可选局部行号参数；不绕过上游锁定与候选机制。
def align(pv: int, line_numbers: list[int] | None = None) -> dict:
    """提交项目级自动或局部对齐，记录任务身份以便失败后追查。"""
    path = WORK / "bridge" / f"PV{pv:03d}" / "bridge.json"
    state = read(path)
    body = {"line_ids": [state["lines"][n - 1]["line_id"] for n in line_numbers]} if line_numbers else {}
    job = api("/api/projects/" + state["project_id"] + "/align", body)
    state["job_id"] = job["id"]
    save(path, state)
    last = None
    while job["status"] in ("queued", "running"):
        message = job.get("message")
        if message != last:
            print("自动处理进度：" + str(message or "正在处理"), flush=True)
            last = message
        time.sleep(2)
        job = api("/api/jobs/" + job["id"])
        save(path.parent / "last-job.json", job)
    if job["status"] != "succeeded":
        raise RuntimeError("自动对齐未完成：" + str(job.get("error") or job["status"]))
    print("原版自动对齐已完成，结果仍需试听验收。", flush=True)
    return job


# 歌曲编号与明确结果 ID 参数；输出目录自动建立，不覆盖历史快照。
def export(pv: int, result_id: str | None = None) -> dict:
    """回收完整项目和完整对齐，检查结构变化并保留所有来源字段。"""
    directory = WORK / "bridge" / f"PV{pv:03d}"
    state = read(directory / "bridge.json")
    base = "/api/projects/" + state["project_id"]
    view = api(base)
    project = view["project"]
    rid = result_id or project.get("active_result_id")
    target = directory / "snapshots" / (time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6])
    save(target / "project.json", json.loads(api(base + "/export/project?download=1", raw=True)))
    save(target / "bridge.json", state)
    changes = []
    current = project["lyrics"]["lines"]
    if [(ln["id"], ln["text"]) for ln in current] != [(ln["line_id"], ln["text"]) for ln in state["lines"]]:
        changes.append("正文或行身份发生结构变化，禁止按新行号盲写游戏")
    if rid:
        alignment = json.loads(api(base + "/export/alignment?download=1&result_id=" + urllib.parse.quote(rid), raw=True))
        save(target / "alignment.json", alignment)
    report = {"project_id": state["project_id"], "result_id": rid, "snapshot": str(target.resolve()),
              "structural_conflicts": changes, "production_deployed": False, "listening_verified": False}
    save(target / "audit.json", report)
    print("完整快照已保存：" + str(target), flush=True)
    return report


def main() -> int:
    """提供中文命令入口；默认启动、导入并打开原版完整网页。"""
    from export_lyrics import ChineseArgumentParser
    parser = ChineseArgumentParser(description="DIVA 与原版 MiliKara 本机桥接")
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    # 操作参数：启动、导入、自动对齐、完整导出或默认工作台。
    parser.add_argument("action", choices=["serve", "import", "align", "export", "workbench"], nargs="?", default="workbench", help="操作")
    # 歌曲编号参数：首批限定四首代表曲，避免误触全库重算。
    parser.add_argument("--pv", type=int, choices=[45, 809, 261, 249], default=45, help="歌曲编号，默认 Dear")
    # 输入缓存参数：可信正文和读音缓存目录。
    parser.add_argument("--cache", type=Path, default=CACHE, help="来源缓存目录")
    # 结果编号参数：导出指定完整结果，不按文本寻找候选。
    parser.add_argument("--result-id", help="完整结果编号")
    # 局部行号参数：仅对指定原始行执行上游局部重跑。
    parser.add_argument("--lines", type=int, nargs="+", help="局部重跑行号")
    args = parser.parse_args()
    try:
        if args.action in {"serve", "workbench"}:
            serve(args.action == "serve")
        if args.action in {"import", "workbench"}:
            state = import_song(args.pv, args.cache)
            if args.action == "workbench":
                webbrowser.open(BASE)
                current = api("/api/projects/" + state["project_id"])["project"]
                if not current.get("results"):
                    align(args.pv)
        if args.action == "align":
            align(args.pv, args.lines)
        if args.action == "export":
            export(args.pv, args.result_id)
        return 0
    except Exception as error:
        print("桥接未完成：" + str(error), file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
