#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""验证第三版真实单曲、歧义保留、严格绑定及版本化安装保护。"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import shutil
import sys
import tempfile

import build_character_timeline as generator
import character_timing_format as fmt
from export_lyrics import generate_timing_cache, install, manifest_files, write_json
from character_timing_format import alignment_evidence

ROOT = Path(__file__).resolve().parents[1]


def require(condition: bool, message: str) -> None:
    """用中文指出行为或数据合同不满足的原因。"""
    if not condition:
        raise ValueError(message)


def expect_failure(action, message: str) -> None:
    """检查非法输入被拒绝，不能把不报错当成自动修复成功。"""
    try:
        action()
    except ValueError:
        return
    raise ValueError(message)


def verify(root: Path) -> dict:
    """在临时目录验证真实PV045、重复运行和导出安装，保留安装现场不变。"""
    original = ROOT / "artifacts/singer-full-export/cache"
    cache = root / "cache"
    cache.mkdir()
    for suffix in (".json", ".srt", ".ruby.tsv", ".ruby.audit.json"):
        shutil.copy2(original / ("PV045" + suffix), cache / ("PV045" + suffix))
    source = cache / "PV045.json"
    first = generator.build(source, root / "first", True)
    second = generator.build(source, root / "second", True)
    require(first == second, "同样输入的字级生成结果不确定")
    require((root / "first/PV045.timing.tsv").read_bytes() == (root / "second/PV045.timing.tsv").read_bytes(), "重复生成时间文件字节不同")
    require(first["line_count"] == 24 and first["candidate_lines"] == 13 and first["published_lines"] == 13, "真实完整单曲覆盖意外改变")
    # 第12句仅为同一原始时刻的取整差；第10句真实跨行101ms仍必须拒绝。
    require(first["runtime"]["lines"][11]["mode"] == "timed"
            and first["runtime"]["lines"][11]["spans"][-1]["steps"][-1]["end_ms"] == 80466
            and len(first["lines"][11].get("quantization_adjustments", [])) == 1, "同一原始边界的1ms差异未正确归一")
    require(first["runtime"]["lines"][9]["mode"] == "fallback"
            and first["lines"][9]["reason"] == "boundary_outside_line", "真实101ms跨行被错误当作取整修复")
    baseline = ROOT / "artifacts/v3-character-timing/export/cache/PV045.timing.audit.json"
    if baseline.exists():
        deployed = json.loads(baseline.read_text(encoding="utf-8-sig"))["runtime"]["lines"]
        require(all(first["runtime"]["lines"][index] == row for index, row in enumerate(deployed)
                    if row["mode"] == "timed"), "已部署且用户验证的字级行发生变化")
    require(first["precision"]["measured_vocal_error_ms"] is None, "未测量却发布了发声精度")
    require(all(row["mode"] == "fallback" or row["spans"] for row in first["runtime"]["lines"]), "启用空的字级行")
    head = first["runtime"]["lines"][0]["spans"][0]
    require(head["start"] == 0 and head["length"] == 1 and head["reading"] == "あたま" and len(head["steps"]) == 3, "一个汉字多个读音没有映射到同一个显示跨度")
    require([unit["kana"] for unit in generator.parse_units("kitten", 0)] == ["き", "っ", "て", "ん"], "促音/拨音被当成普通元音")
    require(generator.parse_units("kya", 0)[0]["kana"] == "きゃ", "拗音被拆成两个发声单元")
    require(fmt.utf16_length("𠮷あ") == 3 and fmt.milliseconds(1634444) == 16344, "索引或绝对毫秒量化错误")
    special = "a\tb\n\\c\r"
    require(fmt.unescape(fmt.escape(special)) == special, "TSV转义未保留原文")
    expect_failure(lambda: fmt.unescape("\\z"), "未知转义未被拒绝")
    ambiguous = alignment_evidence("oo", "ooo")
    require(not any(item["unique_under_this_model"] for item in ambiguous["vowel_candidates"]), "重复元音被伪造为唯一对齐")
    safe = generator.build(source, root / "default", False)
    require(safe["candidate_lines"] == 13 and safe["published_lines"] == 0, "未明确启用代理时间却发布了逐字行")
    grouped = generator.build(source, root / "grouped", True, True)
    require(grouped["published_lines"] == 22 and grouped["runtime"]["schema_version"] == 2,
            "真实PV045合组代理覆盖或协议版本不符")
    require([r["line"] for r in grouped["runtime"]["lines"] if r["mode"] == "fallback"] == [5, 23],
            "未解替换或缺口型被强行填时间")
    require(all(grouped["runtime"]["lines"][i] == row for i, row in enumerate(first["runtime"]["lines"])
                if row["mode"] == "timed"), "合组功能改变了已有严格对齐行")
    require(grouped["lines"][9].get("display_tail", {}).get("basis") == "display_end_proxy",
            "显示行尾被冒充声学或完整口型终点")
    require(any(s["reading"] == "ほほえん" and s["granularity"] == "group"
                for s in grouped["runtime"]["lines"][3]["spans"]), "微笑ん未保留组内边界未知的词组粒度")
    optional = generator.optional_mouth_alignment(generator.parse_units("kitte", 0), "iie")
    require(optional == [[0], [1], [2], [3]], "促音的可选口型路径错误")
    repeated = generator.optional_mouth_alignment(generator.parse_units("oo", 0), "ooo", True)
    require(repeated == [[0], [1, 2], [3]], "重复元音歧义被任意选择单一路径")
    require(generator.optional_mouth_alignment(generator.parse_units("kiki", 0), "i", True) is None,
            "漏失的正常音节被静默删除")
    entry = {"pv_id": 45, "file": "PV045.srt", "sha256": fmt.checksum(cache / "PV045.srt"),
             "singer": {"status": "single_identity"}, "files": [
                 {"file": "PV045" + suffix, "sha256": fmt.checksum(cache / ("PV045" + suffix))}
                 for suffix in (".srt", ".ruby.tsv", ".ruby.audit.json")]}
    write_json(cache / "export-manifest.json", {"schema_version": 3, "entries": [entry]})
    generate_timing_cache(cache, [45], True)
    manifest = json.loads((cache / "export-manifest.json").read_text(encoding="utf-8"))
    require(manifest["schema_version"] == 4 and len(manifest_files(manifest, True)) == 5, "字级文件未纳入成套版本4清单")
    bad = copy.deepcopy(manifest)
    bad["entries"][0]["files"].pop()
    expect_failure(lambda: manifest_files(bad, True), "不完整字级清单未被拒绝")
    expect_failure(lambda: generate_timing_cache(cache, [999999], True), "不存在曲目的字级选择未被拒绝")
    destination = root / "installed"
    install(cache, destination)
    timed_file = destination / "PV045.timing.tsv"
    timed_file.write_bytes(timed_file.read_bytes() + b"\n")
    expect_failure(lambda: install(cache, destination), "覆盖了用户修改过的字级文件")
    # 修改实际Ruby但保留旧审计，必须拒绝绑定，不能只信文件名或已有范围。
    ruby = cache / "PV045.ruby.tsv"
    ruby.write_text(ruby.read_text(encoding="utf-8").replace("あたま", "たま"), encoding="utf-8")
    expect_failure(lambda: generator.build(source, root / "bad-ruby", True), "改变Ruby读音后仍接受旧审计")
    shutil.copy2(original / ruby.name, ruby)
    srt = cache / "PV045.srt"
    srt.write_text(srt.read_text(encoding="utf-8").replace("頭", "首", 1), encoding="utf-8")
    expect_failure(lambda: generator.build(source, root / "bad-srt", True), "改变SRT正文后仍绑定旧源时间")
    return {"状态": "离线逻辑校验通过", "总行数": 24, "严格代理行": 13, "含词组及显示行尾代理": 22,
            "其余行": "第5/23句保留明确原因并回退",
            "确定性": True, "版本4安装保护": True, "转义及UTF16": True, "真实发声精度": "未验证"}


def main() -> int:
    """运行隔离回归并保存中文校验记录，不访问游戏写入路径。"""
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    try:
        with tempfile.TemporaryDirectory(dir=ROOT / "artifacts") as directory:
            result = verify(Path(directory))
        target = ROOT / "artifacts/v3-character-timing/python-validation.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        write_json(target, result)
    except (OSError, ValueError, KeyError) as error:
        print(f"字级回归失败：{error}", file=sys.stderr)
        return 1
    print("通过：真实24句、13行严格/22行含词组代理、原成功行不变、重复歧义保留及安装保护。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
