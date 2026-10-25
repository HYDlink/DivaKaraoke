# 歌唱音频与已知歌词强制对齐：独立可行性核查

2026-10-25。用户授权的离线研究；未改生产口型算法、运行时、覆盖表或安装目录。该文档由子代理独立维护，STATUS/PLAN及整合交付由主代理统一更新。

**结论：值得做，先用Yohane的声学token时段做Dear小实验；Qwen作为独立比较，auto-lrc暂作实现参考。三者都不能直接等同于可靠的逐假名边界。** 本轮已核官方说明与源码，并实际定位、解码、裁剪本机音频；没有下载模型、运行推理或上传音频；后续用户已听验Dear首句A/B声道，不能宣称补好了Dear两行。

## 三个实现究竟输出什么

| 项目 | 核查所得 | 本项目选择 |
|---|---|---|
| Yohane | 罗马字CTC声学token路径，再按规则合并音节；有日语卡拉OK微调模型 | 优先做隔离基准，直接取内部音节起止 |
| Qwen3-ForcedAligner | 音频与文本共同预测时间类别；所查qwen-asr接口的日语默认以nagisa分词 | 第二套证据，不能把默认词时段均分成假名 |
| track-lrc-align / auto-lrc | CNN-RNN后验加动态规划；日语先罗马字化，再进入英语G2P音素系统 | 暂不作为首选日语精细边界生成器 |

这里的“声学”指边界受音频特征约束，不表示每条边界已经人工测量正确。强制对齐即使文本不符、声音缺失，也可能强行返回一条单调路径，必须另设拒绝和负例验证。

### Yohane：最接近当前需求，但需要正确接适配层

官方定位是歌曲与给定歌词生成ASS，日语音节切分经过针对性处理，也明确承认行尾偏短、重叠人声不能处理、输出需检查。[README](https://github.com/Japan7/yohane#readme)

`audio.py`以MMS_FA或Wav2Vec2声学后验作强制路径，合并为TokenSpan；并非按全文字符长度分配整行时长。默认是通用MMS_FA，日语卡拉OK微调模型需要明确指定。[声学实现](https://github.com/Japan7/yohane/blob/main/yohane/audio.py)

`lyrics.py`仅保留a-z、撇号、空格和换行，再用规则切音节。因此不能把「頭の中で…」直接传入；应该使用我们已有的来源唱法罗马音及Ruby审计，保留到原字/词组的消费范围。特殊唱法、促音、拨音、拗音、长音仍须逐例检查。[歌词处理](https://github.com/Japan7/yohane/blob/main/yohane/lyrics.py)

内部`time_lyrics`从首/末token帧取得音节start/end；但ASS生成器会将非末音节的`\k`持续时间延到下一音节起点，并以厘秒取整。这个呈现策略会覆盖间隔，不能拿ASS的持续时长当实际元音终点。实验应直接导出内部start/end和token分数，另外保留动画代理时段。[时间与ASS实现](https://github.com/Japan7/yohane/blob/main/yohane/subtitles.py)

推荐试验模型`NextFire/mms-300m-ForcedAligner-karaoke-ja-Latn`是0.3B、F32、约1.26GB；模型标注CC-BY-NC-SA-4.0，Yohane代码为MIT，两者不能混同。离线研究可以先单独缓存，不把模型打包到Mod。[模型说明](https://huggingface.co/NextFire/mms-300m-ForcedAligner-karaoke-ja-Latn)、[文件体积](https://huggingface.co/NextFire/mms-300m-ForcedAligner-karaoke-ja-Latn/tree/main)、[代码依赖与许可证](https://github.com/Japan7/yohane/blob/main/pyproject.toml)

从配置的卷积步长5×2×2×2×2×2×2=320及16kHz输入可推导约20ms帧步长；实际offset还需按模型输出长度、卷积有效感受野验证。**20ms格点不是20ms实际误差保证，更不能因缓存保存毫秒就声称1ms准确。**[模型配置](https://huggingface.co/NextFire/mms-300m-ForcedAligner-karaoke-ja-Latn/blob/main/config.json)

依赖需隔离：所读main要求Python≥3.10、Transformers 5系列，并通过torch额外依赖引入明确版本的Torch/Torchaudio/TorchCodec；CLI还会拉可选分离器。正式执行前应固定仓库提交和兼容wheel组合，不能将最新安装命令直接作用于现有导出环境。实现还使用Torchaudio私有aligner路径，需实际导入检查。[依赖](https://github.com/Japan7/yohane/blob/main/pyproject.toml)

### Qwen：保留独立价值，但默认粒度和精度有边界

官方ForcedAligner支持日语等11种语言和给定文本对齐，主要适用音频列为Speech；ASR模型支持Singing Voice不能直接外推为对齐器对Vocaloid歌唱的已测精度。已知歌词可以直接调用aligner，无需先运行ASR重听写。[官方模型表与接口](https://github.com/QwenLM/Qwen3-ASR#forcedaligner-usage)

所查`qwen_asr/inference/qwen3_forced_aligner.py`日语路径调用nagisa分词，默认是词片段时间。`fix_timestamp`还会修复非单调类别：短异常吸附邻点，较长异常线性插值。不能笼统说Qwen全部时间都是插值，也不能把修复值当独立声学预测。接入时必须记录raw预测和修复标记；自定义假名单位需确认所固定API确实支持，不能只在词内均分。[处理源码](https://github.com/QwenLM/Qwen3-ASR/blob/main/qwen_asr/inference/qwen3_forced_aligner.py)

原版0.6B配置`timestamp_segment_time=80`，源码类别乘该值后转秒，原始预测是80ms类别格点。后处理会生成其它值，但不会凭此增加声学信息。对快速日语音拍可能不够细；宜先用来定位词组或独立交叉检查。[官方配置](https://huggingface.co/Qwen/Qwen3-ForcedAligner-0.6B/blob/main/config.json)

原版权重文件约1.84GB，Apache-2.0。另有官方原生Transformers的`-hf`变体；两种适配接口与版本应分开固定，不能把不同版本的例程混用。[原版模型文件](https://huggingface.co/Qwen/Qwen3-ForcedAligner-0.6B/tree/main)、[原生变体](https://huggingface.co/Qwen/Qwen3-ForcedAligner-0.6B-hf)

### auto-lrc：确有声学路径，但“支持日语”不等于日语音素专用

官方README列出日语、可选Demucs和声学模型/DTW；依赖锁为较旧Torch/Torchaudio 2.1.2，建议Python3.9/3.10，checkpoint需Git LFS。确切checkpoint总体积本轮未核出，不填估算值。[项目说明](https://github.com/liu-xiaoran/auto-lrc)、[依赖表](https://github.com/liu-xiaoran/auto-lrc/blob/main/requirements.txt)

日语经pykakasi转Hepburn，`gen_phone_gt_opt`再调用`g2p_en.G2p`，其phone_dict是英语音素集合；这不是专门的日语音拍模型。日语单词再细分到音拍需要额外适配和实测，不能当开箱即用精确假名时间。[读音处理](https://github.com/liu-xiaoran/auto-lrc/blob/main/t2l/phonetic.py)、[音素与路径实现](https://github.com/liu-xiaoran/auto-lrc/blob/main/t2l/mtl/utils.py)

声学后验实际进入动态规划，不是均匀分字；时间输出换算步长256/22050×3≈34.83ms。但日语输出单位是转换后的词块，LRC一般只有每块起点。当前main.py还会删除增强LRC的内部时间标记再写磁盘，需调用内部结果而非直接读默认输出。[声学包装](https://github.com/liu-xiaoran/auto-lrc/blob/main/t2l/mtl/wrapper.py)、[LRC换算](https://github.com/liu-xiaoran/auto-lrc/blob/main/t2l/t2l.py)、[CLI保存逻辑](https://github.com/liu-xiaoran/auto-lrc/blob/main/main.py)

仓库代码Apache-2.0；源码注明pykakasi为GPL依赖，checkpoint和分离模型也应各自核许可证。不能仅看根LICENSE就假设整个依赖包可任意再分发。

## 本机最小实验：实际完成与未完成

只读定位沿用`artifacts/non-vocal-library-audit/library-audit.json`，Dear有效默认音频为：

`F:/DivaKaraOkeLyrics/main-extract/rom_steam/rom/sound/song/pv_045.ogg`

实际FFprobe：Vorbis、44100Hz、四声道、200秒，SHA-256为`8cdd3d4d904407579379f0179a8cea45f60b856967c1c043223efb7c6b6dfc6e`。现有审计把它列为两组有效信号的分轨候选；这不是纯人声已听验。

使用用户指定最终注音快照`artifacts/furigana-repair-20261025/final-verified/export/cache`，准备3条运行行，每条两端各留500ms，分别提取0/1和2/3声道对的平均值为16kHz单声道PCM16 WAV，核对真实样本数：

| 运行行 | DSC LYRIC ID | 文本 | 裁剪绝对区间ms | 每份样本数 | 旧口型 |
|---:|---:|---|---:|---:|---|
| 1 | 1 | 頭の中で聞こえる君の声が | 15744–23855 | 129776 | 已启用 |
| 5 | 6 | あの日帰る途中君と二人 | 44188–49855 | 90672 | 回退 |
| 23 | 25 | 君の事をずっと | 151966–158300 | 101344 | 回退 |

**运行行号与原始DSC歌词ID不同**，空行过滤必须保持一致。片段有邻句留边，不能把留边部分也强制套入本句；局部预测时刻必须加裁剪起点恢复全曲绝对时间。

产物：`artifacts/singing-alignment-research/dear-inputs/benchmark-inputs.json`、6份WAV、3份罗马音文本；清单包含全部输入和WAV哈希、已有口型单位、绝对时间和未验证标记。没有改变当前Mod或正式覆盖率。已改用注音线程确认稳定且已部署的final-verified快照实际重跑两次；相对旧final快照，6份WAV的SHA-256、正文、罗马音、裁剪区间与样本数全部一致。输入清单来源和哈希已刷新；验证记录为artifacts/singing-alignment-research/validation.json。

本机RTX4070共12282MiB显存，检查时10527MiB可用；当前Python没有torch、torchaudio、transformers、yohane、qwen_asr、soundfile，用户Hugging Face默认缓存目录也不存在。仅能说硬件值得进行短片段试跑，**CUDA wheel安装、模型显存峰值、速度、对齐质量全部未测**。未下载约GB模型。官方仓库页面和源码通过浏览工具读取成功，shell直接读取raw源码受限失败；没有执行下载来的源码。

## 建议的实施和验收顺序

1. 固定最终注音/SRT/音频哈希；先听查上述两组候选声道，确认真实人声在哪组、有无伴奏或和声。四声道不可直接平均送Yohane（其pipeline对多于两声道会平均），否则会把已分开的信号再混回去。
2. 在独立虚拟环境装固定版本Yohane、兼容Torch及单个日语卡拉OK模型。先不装分离器，跑3个片段；声道不够干净再评估分离。GPU仅用于离线生成，不作为玩家运行依赖。
3. 保存原CTC token帧范围、分数、帧步长、音节映射和所有后处理。先对比第1句边界与口型的“时间差”，第5/23句看能否得到稳定、完整音节序列；对齐器不得从旧口型边界反推自身边界，否则失去独立校验意义。
4. 为同一行试不同留边、邻句联合片段，检查边界稳定性。将伴奏候选、错误读音、删词、重复副歌、长音、促音和重叠人声作为负例，拒绝低信心或不稳定路径。Demucs只分人声/伴奏，不能保证分开两个同时唱歌的角色。
5. 跑Dear全部24行，另选日语快歌、剧情无嘴PV和多人合唱对照；再用Qwen词组级结果独立比较。不能以口型作为声学真值，也不能只挑音频工具成功的句子评价。
6. 量化至少一批人工听验/波形检查参考边界，分别报告起点/终点中位绝对误差、P95及≤50/100ms比例；这些是待测指标，不是当前精度承诺。行尾、同元音长音、无辅音的连续音拍可能没有唯一声学切点，保留词组合组。
7. 通过后才设计独立音频证据旁路：保存模型/音频/读音版本、预测/插值/呈现各类basis，先影子比较；口型与音频冲突时记录待验，不简单平均、不默认为新模型优先。复用现有UTF-16跨度、SRT行显示和整数毫秒缓存，任何来源变更重建绑定，玩家端只加载最终时间数据。

DSC窗口是字幕显示锚点，不是精确发声边界，不能无留边硬裁，尤其当前已证实首音可能先于行显示。Vocal/Non-Vocal标签也不保证能无损相减；本机源是有损Vorbis且已有四声道，应先检查独立声道。若另行相减，必须验证同源时基、增益、相位及残差，不能仅凭采样率相同判断。

## 复现本轮已验证的准备步骤

以下为Git Bash命令，**只准备输入，不会下载模型或生成新的逐字时间**：

```bash
python artifacts/singing-alignment-research/prepare_dear_benchmark.py \
  --cache-dir artifacts/furigana-repair-20261025/final-verified/export/cache \
  --audio-file F:/DivaKaraOkeLyrics/main-extract/rom_steam/rom/sound/song/pv_045.ogg \
  --output-dir artifacts/singing-alignment-research/dear-inputs
```

本轮状态：SOURCE REVIEW VERIFIED / AUDIO DECODE AND CROP VERIFIED；MODEL INFERENCE、ACOUSTIC ACCURACY、LISTENING、IN-GAME EFFECT 均 NOT VERIFIED。

## 用户听验补充（2026-10-25）

用户实际听验已提供的Dear首句片段：B组即原文件零基声道2/3是非常清晰的人声，没有乐器；A组即0/1是纯伴奏。凭据artifacts/singing-alignment-research/dear-channel-listening.json绑定原音频及两个WAV哈希。此前“未听验”是研究时历史状态；本结论限于实际提供的首句片段，不外推全库或每个副歌。

现有伴奏开关审计可复用为人声候选路由：309首歌词默认音频中299首为非空分轨候选、10首结构不满足，非空不自动证明干净人声。不需要先把Dear人声重新模型分离。若音频强制对齐通过实测，音频可作为主计时证据，口型作为独立校验/低信心行回退；不要求双通过、不简单平均、不用旧口型反推音频边界。原逐字渲染、汉字/Ruby跨度及哈希流水线继续复用。
