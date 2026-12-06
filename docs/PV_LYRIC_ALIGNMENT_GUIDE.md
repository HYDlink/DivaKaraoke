# 做 PV 时的歌词逐字对齐实用方案（通用整理）

> 适用场景：手上只有**一首歌的音频**和**一份歌词**（可能只有行级时间轴，甚至完全没有时间轴），想快速做出用于 PV 制作的**逐字时间轴（KTV / Karaoke 字幕）**。

---

## 一、本机已经安装好的工具与环境（无需重装）

本仓库在前期研发中已经在本机配置并验证了离线逐字对齐环境（基于 RTX 4070 / CUDA 12.6）：

1. **Yohane（命令行 / Python 强制对齐核心）**
   - 源码位置：`artifacts/audio-character-timing/yohane/`（含 `yohane` 与 `yohane-cli`）
   - 隔离 GPU 环境：`artifacts/audio-character-timing/gpu-venv/Scripts/python.exe`（`torch 2.8.0+cu126`，CUDA 可用）
   - 本地缓存模型：`NextFire/mms-300m-ForcedAligner-karaoke-ja-Latn`（位于 `artifacts/audio-character-timing/models/`）
   - 特点：底层基于日语卡拉 OK CTC 强制对齐，适合直接从「音频 + 歌词」输出音节/假名级时间戳或 ASS。

2. **MiliKara（带波形试听与微调的网页工作台）**
   - 隔离 GPU 环境：`artifacts/milikara/venv/Scripts/python.exe`（`torch 2.8.0+cu126`，CUDA 可用）
   - 启动入口：`tools/run_milikara.cmd`（启动后访问 `http://127.0.0.1:8766`）
   - 特点：提供完整网页界面，支持原曲/人声/伴奏切换、波形定位、自动对齐、单句锁定与局部重跑、读音编辑、libass 字幕预览与导出。
   - 详细操作见：[MILIKARA_RUNBOOK.md](MILIKARA_RUNBOOK.md)

3. **人声分离（无纯人声分轨时）**
   - 本机 `scripts/run_audio_plan_b_mixed.py` 已验证可调用 `Yohane` 内置的 **Hybrid Demucs**（`torchaudio` 分离管线）从混合歌曲中提取估计人声。

---

## 二、按手头素材情况选择方案

### 情况 A：有歌曲 + 有行级时间轴（SRT / LRC / ASS），缺逐字对齐

这是最常见、成功率最高的情况：

1. **导入对齐工具**：将音频与行级歌词导入 **MiliKara**（推荐，可视化改错快）或直接用 **Yohane** 跑强制对齐。
2. **确认读音**：确保歌词里的汉字、数字、英文简写转成实际唱出来的读音（日语歌曲尤其注意特殊读音与数字读法）。
3. **人声分离可选对照**：如果伴奏很吵导致对齐漂移，用 Hybrid Demucs 抽出人声轨再跑一次；但**不要盲信分离轨**（本库 10 首无分轨曲目实测中，仅 1 首分离人声优于混音直配，其余 9 首混音直配更稳定）。
4. **人工微调与导出**：在 MiliKara 网页（或导出的 ASS 放到 Aegisub）里对照波形听一遍句首、句尾和长音，确认无误后导出 ASS 用于 PV 后期。

### 情况 B：有歌曲 + 只有纯文本歌词（连行级时间轴都没有）

**不要直接拿整首歌 + 一整篇无时间戳纯文本硬跑全自动逐字对齐**，长间奏、重复副歌、和声极易导致整段错位。推荐**两步走**：

1. **第一步：先做出「行级」时间轴（定出每句起止）**
   - **方法 1（最快最稳）**：在 **Aegisub** 或 LRC 打轴工具里听歌快速敲一遍每句的 `Start / End`（一首 3–4 分钟的歌通常 3–5 分钟即可敲完行级）。
   - **方法 2（半自动辅助）**：先用 Hybrid Demucs 提取人声，用 VAD（静音切分）或带歌词提示的 ASR（如 Whisper）生成粗略行级时间轴，再人工拉齐错位句。
2. **第二步：再做「逐字」对齐**
   - 有了行级时间轴后，就回到**情况 A**，交给 **MiliKara / Yohane** 按句（或短上下文窗口）做 CTC 强制对齐，再用波形微调细节。

---

## 三、本仓库实测沉淀的避坑经验（做 PV 必看）

1. **“能跑出时间”不等于“对齐准确”**
   - 本库在 `AUDIO_CHARACTER_TIMING_PLAN.md` 实测过：哪怕喂给 CTC 模型纯伴奏、静音或错误歌词，它依然会强制吐出一条完整的时间路径（分数只是参考，不能当成准确率）。做 PV 前务必抽听关键句（句首起音、长音、副歌切入）。
2. **句边界留边（Padding）与邻句抢音**
   - 按行裁剪音频去对齐时，如果前后留边过大，模型容易把上一句尾音或下一句开头抢进来；留边过小又会切掉气口/拖音。遇到抢音时，对照前后句波形手动收窄即可。
3. **汉字词与连读的视觉观感**
   - 多字汉字词如果模型只给出整词或部分音节边界，不要机械按字数平均分配时长；遇到 1–2 帧（约 20ms）的极短促音或同元音连读，做 PV 扫光时合并为一个视觉节奏组会比强行切碎更自然。
4. **数字与特殊唱法**
   - 歌词中的阿拉伯数字（如 `5200`、`23.4`）或外来词必须先转成实际演唱的假名/音节再喂给对齐模型，否则对齐器会直接跳过或把前后字拖歪。

---

## 四、仓库内相关深度参考文档

如果想查看本仓库在 309 首歌曲上沉淀的完整技术细节、脚本命令与实验记录，可直接查阅：

- [AUDIO_CHARACTER_TIMING_PLAN.md](AUDIO_CHARACTER_TIMING_PLAN.md) — Yohane 核心、CTC 对齐原理、负例（伴奏/静音/错词）与边界稳定性分析
- [AUDIO_PLAN_B_RUNBOOK.md](AUDIO_PLAN_B_RUNBOOK.md) — GPU 批处理脚本入口与命令示例
- [AUDIO_PLAN_B_FEEDBACK_20261026.md](AUDIO_PLAN_B_FEEDBACK_20261026.md) — 混合原轨 vs Hybrid Demucs 人声分离对比、短音/促音合组经验
- [MILIKARA_RUNBOOK.md](MILIKARA_RUNBOOK.md) — MiliKara 网页工作台日常使用与本地端口说明
- [AUDIO_NUMBER_TIMING.md](AUDIO_NUMBER_TIMING.md) — 歌词中数字读法与对齐处理
