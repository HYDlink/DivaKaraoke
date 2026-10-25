# 方案B：GPU音频逐字批处理与23点接续

## 最新显示修复（2026-10-26）

全库新增显示顺序/扫描速度约束，5857处原交叠显示归零；8314行实际逐字显示、253行候选容量不足连续整句。原声学候选不改，Dear用户已验收效果保持。详情AUDIO_CHARACTER_DISPLAY.md；固定B覆盖含显示/原始区别。部署凭据artifacts/audio-plan-b-display-20261026/game-preview/deployment.json。

## 最新试验：2026-10-26

十首无原生人声双路线补扫及六图反馈修复已完成8567行生产加载验证；统一部署凭据artifacts/audio-plan-b-feedback-20261026/game-preview/deployment.json。优先测试PV045、PV809与PV261；Ctrl+G→Lyric保持方案B勾选。精度未验收，详情AUDIO_PLAN_B_FEEDBACK_20261026.md。

2026-10-25，用户要求额度不足时直接开始本地批跑，并在本对话北京时间23:00一次性继续。

## 已实际启动

独立CUDA12.6环境为artifacts/audio-character-timing/gpu-venv，保留原CPU环境。官方Yohane及模型源码/权重未修改；包装层只完成声道解码、已知读音输入、原token保存、假名消费映射、批处理/预览。没有训练、LLM逐句标注或上传音频。

已在RTX4070实际运行同一11例：GPU总推理约0.575秒，张量峰值约1393MiB；热片段约0.03秒，含首次CUDA调用，不含下载/模型加载。CPU/GPU最大原token边界差约20ms，并不代表实际声学误差。凭据artifacts/audio-plan-b/gpu-comparison.json。

已启动可见cmd进度窗口，执行tools/run_audio_plan_b.cmd --all。先Dear（PV045，用户口述Dior），然后41、28、10028、261、615、249、730、810，继而其它成功缓存。PID见artifacts/audio-plan-b/console-pid.txt，实际Python锁见run.lock；若锁指向仍活动进程则不要重复启动。

## 简单入口

- 双击tools/run_audio_plan_b.cmd：默认典型九首；已存在任务时拒绝重复启动。
- 命令行全库：`tools\run_audio_plan_b.cmd --all`。
- 逐行中文进度：artifacts/audio-plan-b/progress.log，可在PowerShell执行`Get-Content artifacts/audio-plan-b/progress.log -Tail 20 -Wait`。
- 方案B独立覆盖：artifacts/audio-plan-b/coverage.md、coverage.json、coverage.csv。
- Dear人工预览：artifacts/audio-plan-b/songs/PV045/review.html。直接用浏览器打开，可跳第1/5/23句、慢速、人声/伴奏切换。上排正文多字词组内部未知，下排假名单元依原token时刻推进；预览不等同游戏渲染验收。

批处理可脱离Codex持续运行，不调用GPT/API。保持主机开机、不要休眠；关闭控制台会停止当前批次，已保存行保留。重跑根据音频/读音/模型/脚本指纹决定能否复用，不能把旧结果当新版本。

## 数据隔离与验收边界

方案A口型2533行及其固定覆盖表保持独立；B不复制A的口型边界作预测，也不会自动替换游戏数据。B先从完整aligned注音来源生成音节；partial/参考读音、无法消费来源的英文或缺音节保留拒绝。复用伴奏开关审计选择非空分轨候选；Dear首句人声已听验，其它曲目/片段仍待内容确认。

B覆盖的“原始候选”只代表模型算出完整路径，含留边敏感行；大于100ms的裁剪差单列，不能当实际误差。正式发布计数保持0，直到用户/独立听验及协议加载验证通过。错误、结构不支持或CUDA内存不足逐行/逐曲记录，不伪造数据、不静默转CPU、不修改第三方算法。

23:00自动化23-b已创建（当前线程、ACTIVE、一次）；先读日志/锁/覆盖，不重复启动已运行批处理。依据用户反馈继续Dear音频边界与上下文验证，准备可应用候选；不要未经确认覆盖方案A。续研完成关闭自动化；唤醒执行仍受当时可用额度和应用运行状态约束。

## Python直接运行示例（Git Bash）

```bash
artifacts/audio-character-timing/gpu-venv/Scripts/python.exe scripts/run_audio_plan_b.py \
  --all \
  --output-dir artifacts/audio-plan-b
```

若只重跑典型曲，将--all改为`--pv-ids 45,41,28,10028,261,615,249,730,810`。不要在全库锁仍活动时重复运行。

## 23点实际接续与可验收产物

此前可见cmd进程曾因脚本LF换行而停在错误后暂停，全库当时并未启动。23点续研修为CRLF，直接完成Dear24句，再启动新窗口；必须以progress.log和run.lock判断实际运行，不能以窗口PID代替计算证据。

Dear第1/5/23句短视频位于artifacts/audio-plan-b/previews/，包含500ms和250ms留边两个声学输出及同源人声，假名填唱按token时段推进。PNG和编码后PNG实际读取，中文说明改用微软雅黑。浏览器离屏截图未成功，HTML交互尚未实际验证；视频声音/准确率等待用户听验。

全库结束后运行以下命令独立核对并补全结构回退曲分母（进行中会拒绝覆盖进度）：

```bash
python scripts/summarize_audio_plan_b.py \
  --output-dir artifacts/audio-plan-b \
  --cache-dir artifacts/v3-iteration-3/export/cache

python scripts/render_audio_plan_b_preview.py \
  --song-dir artifacts/audio-plan-b/songs/PV045 \
  --output-dir artifacts/audio-plan-b/previews
```

## 当前可直接进游戏验收

全库GPU与生产加载已完成，309首8275行游戏候选已备份部署，Dear24/24。Ctrl+G→Lyric→「方案B：音频对齐（取消回到A口型）」已默认勾选；取消立即切回A，不用重播或重新部署。先前段落中的“尚未安装/正式0行”指精度验收：现在是实验候选已装、准确率待用户判断。

独立v4 audio_ctc文件为lyrics/PVnnn.timing.audio.tsv，A文件与SRT/Ruby/歌手不改；309份A哈希保持。B没有完整映射的行整句回退，PV261等没有原生非空人声分轨时不会擅自运行分离器。玩家显示不加载模型或占用GPU做推理。23-b已执行并删除；全批次结束，不再后台计算。

当前DLL E4918E258A2F81187EDC5025DA5A9033912811E36E0A1242833C1CF137F2B073。构建/生产加载/切换/非法文件/离屏/部署通过；听感和真实游戏画面仍待验收。

重建独立游戏候选（Git Bash）：

```bash
python scripts/export_audio_plan_b_preview.py \
  --audio-dir artifacts/audio-plan-b \
  --cache-dir artifacts/v3-iteration-3/export/cache \
  --output-dir artifacts/audio-plan-b/game-preview/cache
```
