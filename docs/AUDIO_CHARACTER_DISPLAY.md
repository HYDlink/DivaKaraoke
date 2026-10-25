# 方案B全库显示顺序与连续动画验证

2026-10-26。用户要求全库离线检测并处理上一句未完成下一句开始、整字瞬跳，且Dear已验收效果保持。这里约束的是显示，原始声学token/假名时间、SRT、Ruby及A口型文件不改。没有使用computer use或改游戏Hook。

## 实际结果

309首11151行已经通过生产C++离线逐段与连续曲线检查。原时间包括回退行窗口，共5857处相邻行交叠；显示副本为0。原正文短段5968、注音短段3099。8567行原逐字候选中8314行保留受约束逐字显示，253行显示窗不足，明确降为连续整句显示，单独列出，不当成逐字通过。PV261原19处交叠全部处理，38行仍逐字显示；Dear24行无需调整。

逐曲报告：artifacts/audio-plan-b-display-20261026/display-coverage.md/json/csv；逐行display-audit.tsv，全部原始/显示正文及注音段display-audit.tsv.motions.tsv。B固定覆盖同步artifacts/audio-plan-b/coverage.md/json/csv；A固定入口artifacts/v3-library/coverage.md/json/csv保持2533行并重新生成，旧表留history。候选完整性、显示约束和声音准确率是不同口径。

## 显示规则

character_display_timing.h在加载B后建立独立副本。相邻行原运动时段交叠时，以既有SRT换行点为争抢区的分界；前行在边界前完成，后行在边界后开始。正文及Ruby全部计入行间检查，不能只看正文而漏掉提前注音。已在顺序范围内的行不因全库修复被统一挪动。

显示扫描以80ms/全宽字等效长度为最低时长，按原跨度分数计算每个运动段的预算；这不是新增声学发音。正文和注音共享原始时间节点，使用有最小间距的单调投影；修改尽量接近原时刻，保持停顿和不同段速度，绝不把整行字数均分为假声学时间。若窗口容不下全部最短时长，降级为同一顺序窗内的连续整句，不冒充满足逐字速度。设置面板分别显示候选、实际逐字显示及容量降级行数。

所有修整均从原始时间重新计算，不累积漂移。关闭实验逐字或切回A不沿用B显示副本；暂停、倒放及跳转只依赖当前绝对时间。没有修改行级显示窗和歌手身份。最大显示修整约1280ms的行仍列入报告供听验，不能把视觉顺序修正说成声音已经重新对准。

## 连续验证而非仅定点截图

生产C++在每行整个显示窗内按60Hz扫描，并在每个运动起止点前后1ms额外检查，要求推进不倒退、无超过速度上限的跳步，所有相邻行显示区间不相交；同时测试短字、注音共享时钟、容量不足拒绝、A隔离、重复加载幂等及绝对时钟求值。

Dear原8个时刻、1080p/4K共16份生产回放图与上一部署逐字节像素完全一致。PV261用户反馈所有区间已生产回放，1080p对照实际读取。回放宿主新增--animation，连续60Hz输出真实DX11帧的压缩PNG，可编码带同钟原音频的MP4；工具逐帧检查两行已唱像素的倒退，并完整解码视频核帧数。像素单调及连续曲线通过不等于自然感或声音准确；没有人工听验的部分继续明确未验收。

## 复现

以下Python示例使用Git Bash换行；不需重跑GPU模型。

```bash
artifacts/lyric-playlist-build/lyric_playlist_regression.exe artifacts/audio-plan-b-display-20261026/game-preview/cache --display-audit artifacts/audio-plan-b-display-20261026/display-audit.tsv

python scripts/report_character_display.py \
  --audit artifacts/audio-plan-b-display-20261026/display-audit.tsv \
  --cache-dir artifacts/audio-plan-b-display-20261026/game-preview/cache \
  --output-dir artifacts/audio-plan-b-display-20261026

artifacts/performance-investigation/display-b-replay-build/lyric_performance_replay.exe artifacts/audio-plan-b-display-20261026/animation-54s artifacts/audio-plan-b-display-20261026/game-preview/cache 261 54300,55600 --animation

python scripts/verify_character_animation.py \
  --frames-dir artifacts/audio-plan-b-display-20261026/animation-54s \
  --audio artifacts/audio-plan-b/songs/PV261/vocal.wav
```

统一构建、备份、部署及独立SHA凭据见本轮game-preview/deployment.json及deployment-independent-verification.json；只有文件存在且核验完成才表示部署成功。


连续动画补充：PV261全部反馈区间生成8段60Hz真实生产回放，共644帧，均完整解码；按生产行身份/透明度识别28次正常淡出，未解释的同一行像素倒退为0。正文和每组Ruby均完成全行60Hz与边界±1ms曲线检查。Dear16份原回放像素一致；声音/自然感仍需人工验收。
