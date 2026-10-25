#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""核对用户六图反例的原始时刻、完整读音和显示合组，不把结构检查当作听验。"""
import copy
import json
from pathlib import Path
import sys

from align_singing_benchmark import digest, save
from export_audio_plan_b_preview import uncertain_short_boundaries

ROOT = Path(__file__).resolve().parents[1]


def read(path: Path) -> dict:
    """以UTF-8读取本地审计，不修改声学原始记录。"""
    return json.loads(path.read_text(encoding="utf-8"))


def run() -> None:
    """用真实反例及必要正反例验证边界修复，保存可追溯结果文件。"""
    root = ROOT / "artifacts/audio-plan-b-feedback-20261026"
    audio = ROOT / "artifacts/audio-plan-b/songs"
    manifest = read(audio / "PV045/input-manifest.json")
    rows = {}
    for item in manifest["items"]:
        number = item["runtime_line"]
        path = audio / "PV045/results" / f"row{number:02d}-vocal.json"
        result = read(path)
        assert [(u["kana"], u["roman"]) for u in result["kana_units"]] == [(u["kana"], u["roman"]) for u in item["reading_units"]]
        original = ROOT / "artifacts/audio-plan-b-context-20261026/songs/PV045/results" / path.name
        assert digest(path) == digest(original), "显示导出不得改写原始声学数据"
        rows[number] = result
    assert len(rows) == 24
    for number in range(1, 24):
        assert rows[number]["tokens"][-1]["end_ms"] <= rows[number + 1]["tokens"][0]["start_ms"]
    assert rows[15]["kana_units"][0]["start_ms"] > rows[14]["kana_units"][-1]["end_ms"]
    assert rows[22]["kana_units"][0]["start_ms"] > rows[21]["kana_units"][-1]["end_ms"]
    assert next(u for u in rows[11]["kana_units"] if u["kana"] == "っ")["end_ms"] - next(u for u in rows[11]["kana_units"] if u["kana"] == "っ")["start_ms"] > 200
    dear = read(root / "game-preview/cache/PV045.audio.audit.json")["runtime"]["lines"]
    target = next(s for s in dear[18]["spans"] if dear[18]["text"][s["start"]:s["start"] + s["length"]] == "事を")
    assert target["granularity"] == "group" and min(s["end_ms"] - s["start_ms"] for s in target["steps"]) > 200
    other = read(root / "game-preview/cache/PV809.audio.audit.json")["runtime"]["lines"][18]
    assert any(other["text"][s["start"]:s["start"] + s["length"]] == "さえ" and s["granularity"] == "group" for s in other["spans"])
    assert not (audio / "PV809/continuous-audit.json").exists(), "PV809坏整曲路径不能混入交付"
    item = {"romaji": "to o", "reading_units": [{"roman": "to"}, {"roman": "o"}]}
    short = {"nominal_frame_stride_ms": 20, "kana_units": [{"roman": "to", "kana": "と", "start_ms": 0, "end_ms": 300}, {"roman": "o", "kana": "を", "start_ms": 320, "end_ms": 340}]}
    assert 1 in uncertain_short_boundaries(item, short)
    gap = copy.deepcopy(short)
    gap["kana_units"][1].update(start_ms=500, end_ms=520)
    assert not uncertain_short_boundaries(item, gap)
    long = copy.deepcopy(short)
    long["kana_units"][1]["end_ms"] = 500
    assert not uncertain_short_boundaries(item, long)
    different = copy.deepcopy(short)
    different["kana_units"][1]["roman"] = "a"
    assert not uncertain_short_boundaries({**item, "romaji": "to a"}, different)
    closure = {"romaji": "zutto", "reading_units": [{"roman": "zu"}, {"roman": "t"}, {"roman": "to"}]}
    syllables = {"nominal_frame_stride_ms": 20, "kana_units": [{"roman": "zu", "kana": "ず", "start_ms": 0, "end_ms": 100}, {"roman": "t", "kana": "っ", "start_ms": 100, "end_ms": 120}, {"roman": "to", "kana": "と", "start_ms": 120, "end_ms": 400}]}
    assert 2 in uncertain_short_boundaries(closure, syllables)
    syllables["kana_units"][1]["end_ms"] = 360
    syllables["kana_units"][2].update(start_ms=360, end_ms=500)
    assert not uncertain_short_boundaries(closure, syllables)
    save(root / "feedback-validation.json", {"status": "真实时序、24行完整消费、显示合组与拒绝反例通过", "acoustic_accuracy": "仍需用户实机听验", "dear_rows": 24, "row14_end_ms": rows[14]["tokens"][-1]["end_ms"], "row15_start_ms": rows[15]["tokens"][0]["start_ms"], "row21_end_ms": rows[21]["tokens"][-1]["end_ms"], "row22_start_ms": rows[22]["tokens"][0]["start_ms"], "raw_files_unchanged": True, "pv809_continuous_rejected": True})
    print("六图反例数据验证通过：完整读音、前后句归属、连读合组、长音/大间隔拒绝；声音未验收。")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    run()
