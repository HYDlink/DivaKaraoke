# 人声音频到逐字歌词：执行与验收计划

2026-10-25。用户已要求制定方案并立即执行。当前正式安装仍为第三轮口型2533行；音频候选单独生成，不直接替换已验证数据。

## 目标与职责

输入为已有有效音频、SRT行显示窗、同源唱法与Ruby审计；输出为带原始声学证据的音节起止、原字/词组/Ruby映射和明确拒绝原因。以音频作为候选主计时证据，口型独立校验或回退，不要求双通过，不简单平均冲突结果。SRT保留行显示与预告，歌手旁路保留身份职责，游戏只加载离线缓存，不安装模型。

整数毫秒是存储分辨率；模型帧步长、裁剪偏移、后处理与实测误差分别记录。不能将连续长音内没有独立证据的字符均分，也不能把汉字读音音拍数当正文字符数。

## A0：冻结输入与隔离环境

- [x] Dear首句用户听验：原四声道0/1纯伴奏、2/3清晰人声；SHA凭据在artifacts/singing-alignment-research/dear-channel-listening.json。
- [x] 运行第1、5、23行已准备六份16k单声道WAV；第5/23行为口型回退，不能用原LYRIC ID索引代替运行行号。
- [x] 固定Yohane仓库提交、日语卡拉OK模型revision、运行环境与依赖清单，在artifacts/audio-character-timing/隔离安装。
- [x] 模型和依赖仅从官方仓库/官方包源/Hugging Face模型页下载；音频不上传，不重解包，不写游戏。

## A1：三个片段真正运行声学对齐（当前第一执行项）

1. 优先用NextFire/mms-300m-ForcedAligner-karaoke-ja-Latn，调用Yohane内部CTC对齐；只取原token帧与内部音节start/end，不从ASS的延长时长倒推。
2. 保存原后验摘要、每token帧范围/分数、音节范围、16k实际样本数、全曲绝对时间；原模型输出与解释性后处理分开。
3. 先跑B组的第1/5/23行；同读音在A伴奏、静音、错误歌词上也可能返回强制路径，必须保存负例，不能以“返回时间”判成功。
4. 对不同留边重跑，比较绝对边界稳定性；辅音/元音起点含义分别标记。原始DSC窗仅限制搜索范围，保留首音提前与尾音越窗的诊断。
5. 同源读音必须完整消费，未知token、缺失音节、非单调/越界、非有限时刻均拒绝；分数阈值须从正反例校准，不预先宣称可靠。

A1完成标准：真实执行至少三段人声与伴奏/静音负例，产物可复现、输入哈希绑定、逐token记录齐全；模型失败保留原异常与中文诊断。此阶段不计入正式覆盖率或声明声学精确。

## A2：读音到正文与精度验收

- 复用现有segment_units与UTF-16消费范围，建立声学token→假名/音拍→正文跨度和Ruby簇映射；完整aligned来源优先。
- partial只允许已唯一定位的来源锚作局部候选；reading_only_anchors和reference_spans不能冒充唯一演唱位置。英语须有独立发音链，不能套日语元音简表。
- 多音拍汉字只有整体跨度确定时保留character整体；多汉字内部不唯一时保留group，不按字均分。所有普通音节保留。
- 第1行与既有口型逐项差异只称“时间差”，不当真值误差。第5/23行重点听验和波形参照；无唯一边界的长音/连音标记不可判定。
- 独立参考听验至少覆盖起音、长音、停顿、句尾、快音拍、重叠演唱；报告起点/终点中位绝对误差、P95、≤50/100ms比例及不可判定数。50/100ms是待验分档，不是承诺。

## A3：整首与跨曲

Dear全部24行；再选PV041（混合角色口型）、PV261（同元音/未知编号）、PV249（日英混合）、无可用口型的剧情PV及实际重叠演唱片段。复用伴奏开关审计路由：歌词默认309首中299个非空分轨候选，10个结构不满足；候选不等于纯人声已确认。没有原生人声时再单独评估分离模型，不能将分离痕迹当原始音频事实。

Qwen可作第二套词组时间证据，但默认日语分词、80ms类别及修复插值单独标记；不在词内均分假名。Yohane对长音/合唱/错误文本仍可能强配，稳定性与负例拒绝必须先过关。

## A4：影子导出、呈现与部署

新候选JSON至少包含audio/model/source/reading/generator指纹、声道、采样率、裁剪起点、帧步长、raw token、音节、正文/Ruby跨度、score/stability/rejection、后处理basis和实测精度状态。audio_ctc与mouth_proxy证据分开存；未通过音频行保留旧口型，双方不可靠回退整句。

先影子对照既有2533行，禁止静默重写旧时序。若正式协议需要audio_ctc新basis，单独升级格式并做坏文件/旧协议/哈希回退测试，不冒用mouth_proxy。通过生产C++、离屏1080p/4K、跳转/暂停/生命周期后再统一构建、打包、备份、直接部署与SHA核对；游戏运行时不强杀。更新artifacts/v3-library/coverage.md及JSON/CSV，分别统计音频/口型/词组/整句回退，不将候选计为已发布。

## 可复现准备命令（Git Bash）

```bash
python artifacts/singing-alignment-research/prepare_dear_benchmark.py \
  --cache-dir artifacts/furigana-repair-20261025/final-verified/export/cache \
  --audio-file F:/DivaKaraOkeLyrics/main-extract/rom_steam/rom/sound/song/pv_045.ogg \
  --output-dir artifacts/singing-alignment-research/dear-inputs
```

执行记录以artifacts/audio-character-timing/下环境、输入、实验与验证清单为准；持续更新STATUS.md、PLAN.md和本表，未完成检查明确保留未验证。

## 首次执行结果（2026-10-25）

A0/A1已实际执行。Yohane固定9b662fc02732243631d2229c43a800bd1eb5a329，模型固定2ab2b5f46539ee284703c281f286b01d2410ee12；独立Python3.12、Torch/Torchaudio2.8.0+cpu、Transformers5.20.2。选择2.8以保留Yohane使用的Torchaudio强制对齐接口；没有安装上游torch额外组或分离器，只导入已审查核心文件，不修改上游源码。模型权重约1.26GB，CPU四线程，GPU未参与。

Dear运行1/5/23行：三段人声、三段缩短250ms留边的人声、三段伴奏、首句静音/错词，共11次真实推理。原始后验NPZ、token帧/分数、Yohane音节和41个已有假名单元的直接token消费映射已保存；未按字均分。模型从隔离缓存完全离线复跑通过。依赖、源代码与清单指纹绑定。

首轮5–8秒片段约0.9–1.5秒推理；只计短片段推理及强制路径，不含下载、加载与全库流程。首句留边变化最大约30ms，第5行约510ms，第23行约751ms；这些是稳定性差异，不是声学误差。人声目标路径平均token分数约0.39–0.52，伴奏约0.017–0.09、静音约0.014、错词约0.232，不能把这些数值解释为正确概率。负例也返回完整路径，证明必须先校准拒绝。

当前正式音频计时仍0行，正式口型2533行不变。下一步为A2：定位5/23行漂移token及片段边缘/长音/邻句因素，增加上下文与边界参照；不要放宽阈值把这两行直接发布。分析报告artifacts/audio-character-timing/analysis/report.md、逐token与负例见dear-verified-run/，假名候选见analysis/kana-candidates.csv。

离线重跑（Git Bash；首次已下载并冻结模型，无需再次联网）：

```bash
artifacts/audio-character-timing/venv/Scripts/python.exe scripts/align_singing_benchmark.py \
  --input-manifest artifacts/singing-alignment-research/dear-inputs/benchmark-inputs.json \
  --source-dir artifacts/audio-character-timing/yohane \
  --model-dir artifacts/audio-character-timing/models \
  --output-dir artifacts/audio-character-timing/dear-verified-run

python scripts/analyze_singing_benchmark.py \
  --experiment-dir artifacts/audio-character-timing/dear-verified-run \
  --output-dir artifacts/audio-character-timing/analysis
```
