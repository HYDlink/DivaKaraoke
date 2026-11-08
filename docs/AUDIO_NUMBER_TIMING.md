# 方案B内部数字读音（2026-11-04）

PV057《ダブルラリアット》第1、10、19、24、27、30行原先全部fallback。来源写85cm、250cm、5200cm、23.4、6300km而非读法，旧B过滤数字造成消费位置错位。

## 实施

完整保留原始来源字母/数字及正文/Ruby跨度。来源已明确写200→nihyaku等读法时沿用；全库实际有69个此类数字段。英文翻译不能当日语发音。裸数字则生成有限数值/逐位读法，小数保留ten、支持全角；超4位整数/3位小数、过多候选、正文数值失配拒绝。单位センチ/キロ复用正文明示假名展开。

各候选用同一人声波形、两种裁剪和完整相邻歌词推理；数字范围平均token评分≥0.25，完整CTC序列概率两次均选择同一读法，对竞争候选至少有ln(10)优势；继续要求100ms裁剪稳定、原行窗及完整消费。平均字母评分偏爱漏掉juu的短读法，因此改用完整CTC概率。概率帧独立保留，可CPU重评；第三方源码/模型不改。这些是候选门槛，不是实际精度保证。

数字只生成内部声学单元，不新增可见注音。多位数字按完整词组推进，不伪造每个数字单独的发音边界；未经竞争读法复核的默认数字候选禁止导出。

## 结果

全库113行正文含数字：52行已有时间保持、14行可构造裸数字候选、47行仍有来源或映射问题。逐句/相邻1–2行上下文实跑后，PV057六行通过，另8目标仍拒绝。

|数字|采用内部唱法|
|---|---|
|85|はちじゅうご / hachijuugo|
|250|にひゃくごじゅう / nihyakugojuu|
|5200|ごせんにひゃく / gosennihyaku|
|23.4|にじゅうさんてんよん / nijuusantenyon|
|6300|ろくせんさんびゃく / rokusensanbyaku|

原9146行时间保持，仅PV057时间文件改变，25/31→31/31。全库原始9152、实际字/词8902、容量250；仍245首至少一行回退。A2533、MiliKara119及Dear保持。

产物artifacts/b-numbers-20261104，含现场快照、number-scan.json、number-source-evidence.json、各完整读法token/概率帧、posterior-comparison、chosen-manifest及候选。剩余完整清单在candidate-report，固定覆盖表同步artifacts/v3-library/coverage.md/json/csv。

## 验证及交付

309首9152生产加载/显示顺序/短字/容量回归、A/B/MiliKara真实字体1080p/4K全库审计通过。六行真实数字、全角小数、数值失配拒绝、未验证默认导出拒绝、Dear24行单元保持检查通过。统一DLL构建及独立装载通过；没有改Hook/偏移。

PV057 119–128秒真实DX11 541帧配原人声MP4完整解码，未解释像素倒退0，已查看122秒数字渐变进行中图像，无新增数字Ruby。声音/游戏自然感仍为IN-GAME VERIFICATION REQUIRED。安装状态见本批deployment及独立核验凭据。

以下Git Bash命令：第一条用GPU，第二条只重评已有帧。

```bash
artifacts/audio-character-timing/gpu-venv/Scripts/python.exe scripts/repair_audio_numbers.py \
  --cache-dir artifacts/b-numbers-20261104/installed-cache \
  --output-dir artifacts/b-numbers-20261104/context \
  --context

artifacts/audio-character-timing/gpu-venv/Scripts/python.exe scripts/repair_audio_numbers.py \
  --cache-dir artifacts/b-numbers-20261104/installed-cache \
  --output-dir artifacts/b-numbers-20261104/context \
  --rescore-only
```
