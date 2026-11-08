#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""方案B独立GPU批处理：只消费已有音频/歌词，断点续跑、独立统计与Dear人工预览。"""
import ctypes
import datetime
import html
import json
import os
from pathlib import Path
import re
import statistics
import subprocess
import sys
import time
import wave

from align_singing_benchmark import ChineseParser, align_case, digest, load_reviewed_core, prepare_model, read_wave, save
import build_character_timeline as reading_tools
from audit_audio_clock import audio_clock
from audio_reading_units import build as build_audio_reading

ROOT = Path(__file__).resolve().parents[1]


def log(root: Path, message: str) -> None:
    """同步输出中文控制台进度和可供定时任务接续的日志。"""
    line = datetime.datetime.now().isoformat(timespec="seconds") + " " + message
    print(line, flush=True)
    with (root / "progress.log").open("a", encoding="utf-8") as stream:
        stream.write(line + "\n")


def is_running(pid: int) -> bool:
    """只查询既有批处理PID是否仍活动，不结束任何进程。"""
    ctypes.windll.kernel32.OpenProcess.restype = ctypes.c_void_p
    ctypes.windll.kernel32.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
    ctypes.windll.kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
    if not handle:
        return False
    code = ctypes.c_ulong()
    try:
        return bool(ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code))) and code.value == 259
    finally:
        ctypes.windll.kernel32.CloseHandle(handle)


def cut_wave(source: Path, target: Path, start_ms: int, end_ms: int) -> int:
    """从已解码人声或伴奏按实际样本切片，绝对时刻不累计取整。"""
    with wave.open(str(source), "rb") as stream:
        total = stream.getnframes()
        first, last = max(0, round(start_ms * 16)), min(total, round(end_ms * 16))
        stream.setpos(first)
        data = stream.readframes(last - first)
    with wave.open(str(target), "wb") as stream:
        stream.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        stream.writeframes(data)
    return last - first


# 输入模式参数：原生分轨、混合原轨或模型分离；后两种必须明确给出已生成的单声道目标文件。
# 目标音频参数：独立保存的16k单声道混合或分离结果，不覆盖原始OGG。
def prepare_song(cache: Path, entry: dict, track: dict, directory: Path,
                 input_mode: str = "native", target_audio: Path | None = None, selected_rows: set[int] | None = None) -> dict:
    """从完整注音来源独立构造音频输入，不读取口型时间或据其裁剪。"""
    pv = int(entry["pv_id"])
    prefix = f"PV{pv:03d}"
    audio = Path(track["audio"])
    source_files = [cache / (prefix + suffix) for suffix in (".json", ".srt", ".ruby.tsv", ".ruby.audit.json")]
    inputs = {str(path.resolve()): digest(path) for path in source_files + [audio] + ([target_audio] if target_audio else [])}
    if inputs[str(audio.resolve())].lower() != track["audio_sha256"].lower():
        raise ValueError("音频与既有伴奏审计哈希不一致，拒绝猜测来源。")
    timeline = json.loads(source_files[0].read_text(encoding="utf-8"))
    clock = audio_clock(timeline)
    if clock["offset_ms"] is None:
        raise ValueError("DSC音乐播放起点不唯一，不能把音频零点猜作PV零点。")
    audio_to_pv_ms = clock["offset_ms"]
    rows = reading_tools.read_srt_binding(source_files[0], timeline)
    audit = json.loads(source_files[3].read_text(encoding="utf-8"))
    readings = {r["runtime_index"]: r for r in audit["rows"] if r.get("runtime_index")}
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=channels:format=duration", "-of", "json", str(audio)], capture_output=True, check=True)
    metadata = json.loads(probe.stdout)
    channels = metadata["streams"][0]["channels"]
    # 延续既有伴奏开关的布局候选：pair1/3为人声候选，不将非空声道宣称全曲听验。
    vocal_channels = [i for i in range(channels) if i // 2 in (1, 3)]
    backing_channels = [i for i in range(channels) if i not in vocal_channels]
    if input_mode == "native" and (not vocal_channels or not backing_channels):
        raise ValueError("该音频没有既有布局中的独立人声候选声道。")
    if input_mode not in {"native", "mixed", "separated"} or input_mode != "native" and target_audio is None:
        raise ValueError("非原生分轨输入必须提供明确来源的目标音频。")
    directory.mkdir(parents=True, exist_ok=True)
    full = {}
    for name, selected in [("vocal", vocal_channels), ("accompaniment", backing_channels)]:
        target = directory / (name + ".wav")
        if input_mode != "native" and name == "vocal":
            import shutil
            with wave.open(str(target_audio), "rb") as stream:
                if stream.getnchannels() != 1 or stream.getframerate() != 16000 or stream.getsampwidth() != 2:
                    raise ValueError("补充分轨目标必须为16k单声道PCM16。")
            shutil.copy2(target_audio, target)
            full[name] = target
            continue
        if input_mode != "native":
            selected = list(range(channels))
        expression = "+".join(f"{1 / len(selected):.9f}*c{i}" for i in selected)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(audio), "-af", "pan=mono|c0=" + expression,
                        "-ar", "16000", "-c:a", "pcm_s16le", str(target)], capture_output=True, check=True)
        full[name] = target
    items, unresolved = [], []
    duration = round(float(metadata["format"]["duration"]) * 1000)
    for number, row in enumerate(rows, 1):
        # 选择行参数：补扫只构造明确未覆盖行，正常主批处理默认仍处理全曲。
        if selected_rows is not None and number not in selected_rows:
            continue
        try:
            reading = readings[number]
            if reading["japanese"] != row["text"]:
                raise ValueError("没有完整唯一来源读音，参考注音不当成演唱真值。")
            prepared_reading = build_audio_reading(reading)
            # SRT使用PV时钟；先扣除真实播放起点裁音频，再按实际采样点恢复PV时钟。
            start = max(0, round((row["start_ms"] - audio_to_pv_ms - 500) * 16)) / 16
            end = min(duration, round((row["end_ms"] - audio_to_pv_ms + 500) * 16) / 16)
            if end <= start:
                raise ValueError("该歌词窗位于有效音频范围以外。")
            item = {"runtime_line": number, "lyric_id": row["lyric_id"], "text": row["text"], **prepared_reading,
                    "display_start_ms": row["start_ms"], "display_end_ms": row["end_ms"], "crop_start_ms": start, "crop_end_ms": end,
                    "audio_to_pv_ms": audio_to_pv_ms, "alignment_offset_ms": start + audio_to_pv_ms,
                    "candidates": []}
            for name, selected in [("vocal", vocal_channels), ("accompaniment", backing_channels)]:
                target = directory / f"row{number:02d}-{name}.wav"
                samples = cut_wave(full[name], target, start, end)
                item["candidates"].append({"file": str(target.resolve()), "channels_zero_based": ([2, 3] if name == "vocal" else [0, 1]) if input_mode == "native" else [0],
                                           "actual_channels_zero_based": selected if input_mode == "native" else [], "input_mode": input_mode,
                                           "sample_count": samples, "sha256": digest(target)})
            items.append(item)
        except (ValueError, KeyError) as error:
            unresolved.append({"line": number, "text": row["text"], "reason": str(error)})
    if any(digest(Path(path)) != value for path, value in inputs.items()):
        raise ValueError("准备期间来源变化，停止该曲。")
    result = {"scheme": "B", "pv_id": pv, "title": track["title"], "line_count": len(rows), "inputs": inputs,
              "items": items, "unresolved_rows": unresolved, "full_audio": {k: str(v.resolve()) for k, v in full.items()},
              "input_mode": input_mode, "audio_clock": clock,
              "voice_identity": "Dear首句用户确认；其他曲及其它片段仅继承非空分轨候选，待听验" if input_mode == "native" else
                  "混合原轨，未经分离" if input_mode == "mixed" else "模型分离的人声估计，非原生纯人声"}
    save(directory / "input-manifest.json", result)
    return result


def write_coverage(root: Path, songs: list[dict], planned: int, running: bool) -> None:
    """方案B单独统计已算候选、留边敏感和待验，不混入方案A可用行。"""
    result = {"scheme": "B", "status": "批处理进行中" if running else "本批处理结束", "planned_songs": planned,
              "processed_songs": len(songs), "candidate_lines": sum(s.get("candidate_lines", 0) for s in songs),
              "production_audio_lines": 0, "records": songs, "precision": "候选不代表准确；留边差异不是声学误差"}
    save(root / "coverage.json", result)
    lines = ["# 方案B：独立音频对齐覆盖表", "", f"{result['status']}：计划{planned}首、已处理{len(songs)}首；原始候选{result['candidate_lines']}行，正式发布0行。", "",
             "候选含未通过稳定性或未听验行，用于人工比较；不与方案A口型2533行相加。无事件、未知或读音不完整不会按字均分。", "",
             "|PVID|曲名|原始候选/总行|留边敏感行|状态|", "|---|---|---:|---|---|"]
    for song in songs:
        lines.append(f"|{song['pv_id']}|{song.get('title','').replace('|','／')}|{song.get('candidate_lines',0)}/{song.get('lines',0)}|{','.join(map(str,song.get('sensitive_rows',[])))}|{song['status']}|")
    (root / "coverage.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    import csv
    with (root / "coverage.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["PVID", "曲名", "总行", "原始候选", "留边敏感行", "状态"])
        for s in songs:
            writer.writerow([s["pv_id"], s.get("title", ""), s.get("lines", 0), s.get("candidate_lines", 0), ",".join(map(str,s.get("sensitive_rows",[]))), s["status"]])


def make_preview(directory: Path, manifest: dict) -> None:
    """生成可直接打开的Dear声学候选预览，正文词组与假名单元都按真实token时间推进。"""
    rows = []
    for item in manifest["items"]:
        path = directory / "results" / f"row{item['runtime_line']:02d}-vocal.json"
        if path.exists():
            result = json.loads(path.read_text(encoding="utf-8"))
            if result.get("kana_units"):
                rows.append({**item, "kana_units": result["kana_units"]})
    encoded = json.dumps(rows, ensure_ascii=False).replace("<", "\\u003c")
    template = '''<!doctype html><meta charset="utf-8"><title>Dear · 方案B人工验收</title>
<style>body{margin:36px;background:#101b2b;color:#e8f0fa;font:18px "Meiryo","Microsoft YaHei",sans-serif}audio{width:100%}button,select{padding:10px;margin:6px;background:#203650;color:white;border:1px solid #54708d;border-radius:6px}.body{font-size:42px;margin:30px 0 12px}.kana{font-size:29px;line-height:2.2}.unit{position:relative;display:inline-block;margin-right:4px;white-space:pre;color:#61758a}.fill{position:absolute;left:0;top:0;overflow:hidden;white-space:pre;color:#40e0c2}#note{color:#afc4d8}#time{font-family:monospace}</style>
<h1>Dear / PV045 · 方案B</h1><p>独立声学CTC候选，未判定准确。上排多字词组内部边界未知；下排假名单元按原token边界推进。可以重点比较第5、23句。</p>
<audio id="audio" controls src="vocal.wav"></audio><div><button onclick="track('vocal.wav')">人声</button><button onclick="track('accompaniment.wav')">伴奏对照</button><select id="jump"></select><button onclick="go()">播放所选句</button><button onclick="a.playbackRate=.75">0.75倍</button><button onclick="a.playbackRate=1">正常速度</button></div><p id="time"></p><div id="body" class="body"></div><div id="kana" class="kana"></div><p id="note"></p>
<script>const clockOffset=__CLOCK_OFFSET__,rows=__ROWS__,a=document.getElementById('audio'),sel=document.getElementById('jump');let active=-1;
a.addEventListener('loadedmetadata',()=>{const t=new URLSearchParams(location.search).get('time');if(t!==null)a.currentTime=+t});
for(const r of rows){const o=document.createElement('option');o.value=r.runtime_line;o.textContent=`第${r.runtime_line}句 ${r.text}`;sel.appendChild(o)}
function track(src){const t=a.currentTime,p=!a.paused;a.src=src;a.addEventListener('loadedmetadata',()=>{a.currentTime=t;if(p)a.play()},{once:true})}
function go(){const r=rows.find(x=>x.runtime_line===+sel.value);a.currentTime=Math.max(0,(r.display_start_ms-clockOffset)/1000-.4);a.play()}
function unit(text,ids){const e=document.createElement('span');e.className='unit';e.textContent=text;const f=document.createElement('span');f.className='fill';f.textContent=text;f.style.width='0%';e.appendChild(f);e.ids=ids;return e}
function progress(u,t){return Math.max(0,Math.min(1,(t-u.start_ms)/(u.end_ms-u.start_ms)))}
function tick(){const t=a.currentTime*1000+clockOffset;document.getElementById('time').textContent=`全曲时刻 ${(t/1000).toFixed(3)} 秒`;let r=rows.find(x=>t>=x.display_start_ms&&t<=x.display_end_ms);if(!r)r=rows.find(x=>t<x.display_start_ms)||rows[rows.length-1];if(r&&active!==r.runtime_line){active=r.runtime_line;for(const id of ['body','kana'])document.getElementById(id).replaceChildren();for(const s of r.reading_segments){const ids=Array.from({length:s.last_unit-s.first_unit},(_,i)=>s.first_unit+i);document.getElementById('body').appendChild(unit(s.text,ids))}r.kana_units.forEach((u,i)=>document.getElementById('kana').appendChild(unit(u.kana,[i])));document.getElementById('note').textContent=`第${r.runtime_line}句｜${r.text}｜原始音频候选，口型时间未参与预测`;}if(r)for(const e of document.querySelectorAll('.unit')){const p=e.ids.length?e.ids.reduce((v,i)=>v+progress(r.kana_units[i],t),0)/e.ids.length:0;e.querySelector('.fill').style.width=100*p+'%'}requestAnimationFrame(tick)}tick();</script>'''
    (directory / "review.html").write_text(template.replace("__ROWS__", encoded).replace("__CLOCK_OFFSET__", str(manifest.get("audio_clock", {}).get("offset_ms", 0))), encoding="utf-8")


def run(args) -> None:
    """单模型在GPU上持续批跑，逐行落盘、逐曲更新覆盖并保留失败；不需要LLM在线参与。"""
    import torch
    root = args.output_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    lock = root / "run.lock"
    if lock.exists():
        previous = json.loads(lock.read_text(encoding="utf-8"))
        if is_running(previous["pid"]):
            raise ValueError("已有方案B批处理在运行，未重复启动。")
        lock.rename(root / f"stale-lock-{time.time_ns()}.json")
    with lock.open("x", encoding="utf-8") as stream:
        json.dump({"pid": os.getpid(), "started": datetime.datetime.now().isoformat(), "device": "cuda"}, stream)
    try:
        if not torch.cuda.is_available():
            raise ValueError("CUDA不可用；本命令不静默退回CPU。")
        torch.set_num_threads(4)
        # 长批次中算法或整批输入清单变动即停止，不能将旧内存代码记成新源码版本。
        dependency_paths = [Path(__file__), ROOT / "scripts/align_singing_benchmark.py", ROOT / "scripts/audit_audio_clock.py", ROOT / "scripts/audio_reading_units.py", ROOT / "scripts/audio_number_reading.py", ROOT / "scripts/recover_audio_katakana.py", Path(reading_tools.__file__),
                            Path(reading_tools.reading.__file__), args.cache_dir / "export-manifest.json"]
        dependency_hashes = {str(path.resolve()): digest(path) for path in dependency_paths}
        model, model_lock = prepare_model(ROOT / "artifacts/audio-character-timing/models", False)
        modules = load_reviewed_core(ROOT / "artifacts/audio-character-timing/yohane")
        engine = modules[0].Wav2Vec2ForcedAligner(str(model))
        engine.model.eval()
        save(root / "environment.json", {"model": model_lock, "gpu": torch.cuda.get_device_name(), "torch": torch.__version__,
                                         "runner_sha256": digest(Path(__file__)), "dependencies": dependency_hashes})
        entries = json.loads((args.cache_dir / "export-manifest.json").read_text(encoding="utf-8"))["entries"]
        tracks = json.loads((ROOT / "artifacts/non-vocal-library-audit/library-audit.json").read_text(encoding="utf-8"))["tracks"]
        tracks = {int(t["pv_id"]): t for t in tracks if t["variant"] == "默认" and t.get("in_lyric_cache")}
        preferred = [45, 41, 28, 10028, 261, 615, 249, 730, 810]
        selected = {int(x) for x in args.pv_ids.split(",")} if not args.all else {int(e["pv_id"]) for e in entries}
        entries = sorted([e for e in entries if int(e["pv_id"]) in selected], key=lambda e: (preferred.index(int(e["pv_id"])) if int(e["pv_id"]) in preferred else 1000 + int(e["pv_id"])))
        songs = []
        log(root, f"方案B已启动：GPU={torch.cuda.get_device_name()}，计划{len(entries)}首；Dear与典型曲优先，所有结果独立保存。")
        for index, entry in enumerate(entries, 1):
            if any(digest(Path(path)) != value for path, value in dependency_hashes.items()):
                raise ValueError("算法或整批输入已变化，已停止批处理；保留逐行结果，待新版本重跑。")
            pv = int(entry["pv_id"])
            directory = root / "songs" / f"PV{pv:03d}"
            track = tracks.get(pv)
            song = {"pv_id": pv, "title": track.get("title", "") if track else "", "status": "待处理", "lines": 0, "candidate_lines": 0, "sensitive_rows": []}
            try:
                if not track or track["category"] != "active_split_candidate":
                    raise ValueError("既有审计没有非空独立人声候选，暂不运行分离模型。")
                manifest = prepare_song(args.cache_dir, entry, track, directory)
                song["lines"] = manifest["line_count"]
                inputs_hash = digest(directory / "input-manifest.json")
                result_dir = directory / "results"
                old_lock = directory / "result-lock.json"
                signature = {"inputs": inputs_hash, "runner": digest(Path(__file__)), "core_runner": digest(ROOT / "scripts/align_singing_benchmark.py"), "model": model_lock["revision"]}
                resumable = old_lock.exists() and json.loads(old_lock.read_text(encoding="utf-8")) == signature
                save(old_lock, signature)
                for item in manifest["items"]:
                    number = item["runtime_line"]
                    try:
                        path = result_dir / f"row{number:02d}-vocal.json"
                        trimmed = result_dir / f"row{number:02d}-vocal_trim250.json"
                        if not (resumable and path.exists() and trimmed.exists()):
                            clip = Path(next(c for c in item["candidates"] if c["channels_zero_based"][0] == 2)["file"])
                            waveform = read_wave(clip)
                            align_case(engine, modules, item, waveform, item["romaji"], "vocal", item["alignment_offset_ms"], result_dir)
                            align_case(engine, modules, item, waveform[:, 4000:-4000], item["romaji"], "vocal_trim250", item["alignment_offset_ms"] + 250, result_dir)
                        a, b = [json.loads(p.read_text(encoding="utf-8")) for p in (path, trimmed)]
                        if not a.get("kana_units") or len(a["tokens"]) != len(b["tokens"]):
                            raise ValueError("声学token到假名单元未完整对应。")
                        change = max(abs(x[k] - y[k]) for x, y in zip(a["tokens"], b["tokens"]) for k in ("start_ms", "end_ms"))
                        if change > 100:
                            song["sensitive_rows"].append(number)
                        song["candidate_lines"] += 1
                        log(root, f"[{index}/{len(entries)}首] PV{pv:03d} 第{number}/{song['lines']}句完成，留边最大变化{change:.1f}毫秒（非真实误差）。")
                    except Exception as error:
                        save(result_dir / f"row{number:02d}-failure.json", {"状态": "该行未完成", "原因": str(error), "类型": type(error).__name__})
                        log(root, f"PV{pv:03d} 第{number}句未完成，已保存诊断，继续下一句。")
                        torch.cuda.empty_cache()
                song["status"] = "原始候选已算，待人工验收"
                song["reading_unresolved"] = manifest["unresolved_rows"]
                if pv == 45:
                    make_preview(directory, manifest)
                    log(root, "Dear独立预览已生成：" + str(directory / "review.html"))
            except Exception as error:
                song.update(status="未完成/结构回退", reason=str(error), error_type=type(error).__name__)
                log(root, f"PV{pv:03d} 未完成：{error}；不会影响其它曲目。")
            songs.append(song)
            write_coverage(root, songs, len(entries), True)
        write_coverage(root, songs, len(entries), False)
        log(root, "方案B本批处理结束；覆盖表已更新，正式方案A和游戏文件未修改。")
    finally:
        if lock.exists():
            lock.unlink()


def main() -> int:
    """提供低消耗命令行入口，默认典型曲，显式--all可全库断点批跑。"""
    sys.stdout.reconfigure(encoding="utf-8")
    parser = ChineseParser(description="方案B独立GPU批处理。", add_help=False, usage="%(prog)s [选项]")
    parser._optionals.title = "选项"
    parser.add_argument("-h", "--help", action="help", help="显示帮助")
    # 输入缓存参数：只读取已有成套歌词，不修改当前方案A缓存。
    parser.add_argument("--cache-dir", type=Path, default=ROOT / "artifacts/v3-iteration-3/export/cache", help="成功歌词缓存")
    # 输出目录参数：独立保存方案B覆盖表、缓存、日志及预览。
    parser.add_argument("--output-dir", type=Path, default=ROOT / "artifacts/audio-plan-b", help="方案B独立产物目录")
    # 曲目参数：默认Dear及八首典型曲，不需要手写每条命令。
    parser.add_argument("--pv-ids", default="45,41,28,10028,261,615,249,730,810", help="逗号分隔PVID")
    # 全库参数：处理现有309首，结构或读音失败保留回退，不伪造覆盖。
    parser.add_argument("--all", action="store_true", help="批跑全部成功歌词缓存")
    args = parser.parse_args()
    if not args.output_dir.resolve().is_relative_to(ROOT / "artifacts"):
        print("方案B输出必须位于项目artifacts目录。")
        return 2
    try:
        run(args)
    except Exception as error:
        print("方案B批处理未启动或已停止：" + str(error), flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
