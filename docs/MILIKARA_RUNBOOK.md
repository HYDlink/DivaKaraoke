# 原版 MiliKara 与 DIVA 使用说明

2026-10-27。原版 1.2.0 / cf4c55b35d24edf925f85152508a11a3e49cd49c，源码零修改。本机工作台、四首自动对齐、完整结果回收、生产加载和部署已经实跑；声音精度及游戏内实际效果仍需用户验收。

## 日常使用

1. 双击 `tools/run_milikara.cmd`，默认 Dear。首次导入自动对齐，已有结果直接保留。网页地址为 http://127.0.0.1:8766 ，只监听本机。
2. 首次打开原版页面时选择右上角“详细模式”，从左上项目列表选择 DIVA PV045。也已创建 PV809、PV261、PV249；原版网页没有项目深链接，启动器不会伪造无效的链接参数。浏览器会记住最后打开的项目。
3. 底部可切原曲、人声、伴奏，点击波形定位。人工检查页可改时间、锁定、局部重跑、对比和采用候选；注音页可编辑读音；导出页可试听和导出混音。所有功能均是上游原版页面。
4. 双击 `tools/sync_milikara.cmd` 回收默认 Dear 的当前完整结果，自动构建、生产校验、备份和部署。游戏正在运行时会停止部署，正常退出后重新同步。
5. 游戏 Ctrl+G → Lyric → 勾选“MiliKara：原版工作台候选（优先于A/B）”。取消后恢复原 A/B 选择。缺少 MiliKara 文件或未解行整句回退，不混用 A/B。首次交付保持用户既有 A/B 默认选择。

游戏 Mod 的 `tools` 目录也已安装两个入口，转到本项目的隔离环境；不是可脱离本机目录的公开发行包。

## 已验证范围

|歌曲|完整行|生产可表示行|实际逐字显示|音频身份|
|---|---:|---:|---:|---|
|PV045 Dear|24|24|24|原生布局分轨，首句人声此前由用户听验|
|PV809|45|42|42|既有原生布局候选，纯度仍待听验|
|PV261|38|38|38|混合原轨，没有伪装成纯人声|
|PV249|45|15|15|既有原生布局候选；英语及缺完整读音行保留待处理|

119/152 表示能够完整转换并被生产加载，不是119行精度已确认。旧A仍2533/11151，旧B仍8567/11151；B实际逐字显示8314行、253行容量降级。三条路线不能相加。固定报告为 `artifacts/v3-library/coverage.md/json/csv`，每次同步按实际缓存重生，并保留历史。

实际完成了 Dear 三轨播放、波形、时间修改保存、浏览器刷新、锁定、局部重跑及采用、读音编辑器保存、混音试听与WAV导出、原版libass字幕预览。重启服务后四个完整项目逐字段相同，混音文件仍可读取。测试性10ms人工修改已恢复模型时间，完整人工历史与锁定快照保留。

原版网页 ASS/libass 与 DIVA DX11 分别验证，不承诺像素相同。浏览器播放推进不等于本轮声音听验；游戏部署不等于实机通过。

## 安全回写

- `artifacts/milikara/bridge/PVnnn/bridge.json` 保存输入SHA、原行号、LYRIC ID、原版行/片段/单元ID、UTF-16与Python字符边界、来源读音消费、音轨身份与零点。
- 服务运行中只通过公开API操作项目，不直接写 `project.json`。项目和声学缓存分别在 `artifacts/milikara/projects` 与 `artifacts/milikara/home`，旧Yohane环境、模型和A/B缓存不改。
- 新旁路为 `PVnnn.timing.milikara.tsv`，协议v5逐条保存 `milikara_ctc/manual/held/tail/mixed`。原始时刻、最终时刻、人工历史、候选和完整模型快照保存在导出审计中。v4拒绝这些标签，v5拒绝旧口型及audio_ctc混标。
- 正文拆并、读音单位改变或源缓存变化时，拒绝盲写并保留原项目。首版不自动重建结构性修改后的SRT/Ruby/歌手整套映射；请保留新项目并进行显式映射修订。时间修订且单位不变可正常回写。
- 缺完整可信唱法的行保留正文和原因，暂停该行自动对齐；默认词典不会覆盖已知唱法。

当前未安装上游可选 `audio-separator`，本轮使用已有完整音轨或明确混合原轨，没有自动新增分离权重。原版AI、外部歌词抓取、烧录整曲视频等外围能力未逐项验收；没有将其标为通过。四首链路不依赖这些能力。

## 命令示例

Windows日常使用推荐两个双击入口。下列续行形式用于 Git Bash，按每个参数独占一行展示。

```bash
artifacts/milikara/venv/Scripts/python.exe scripts/milikara_bridge.py \
  --pv 45

artifacts/milikara/venv/Scripts/python.exe scripts/sync_milikara.py \
  --pv 45 809 261 249

artifacts/milikara/venv/Scripts/python.exe scripts/sync_milikara.py \
  --pv 45 \
  --candidate-only

artifacts/milikara/venv/Scripts/python.exe scripts/export_milikara.py \
  --pv 45 \
  --output artifacts/milikara/candidate/cache

artifacts/milikara/venv/Scripts/python.exe scripts/verify_milikara.py
artifacts/milikara/venv/Scripts/python.exe scripts/summarize_milikara.py
python scripts/setup_milikara.py
```

局部自动重跑使用 `milikara_bridge.py align --pv 45 --lines 2`；网页会生成局部候选，用户可试听后采用，不自动覆盖锁定单元。

## 故障恢复与回滚

安装日志 `artifacts/milikara/setup.log`，服务日志 `server.log`，桥接任务 `bridge/PVnnn/last-job.json`，构建和生产验证分别在 `build.log`、`production-validation.log`。模型固定为本地revision 2ab2b5f46539ee284703c281f286b01d2410ee12；启动时禁止模型联网下载。

导入逐步保存状态，可重复执行；来源变化报冲突，不能清掉人工项目再导入。任务进程重启后上游内存任务记录消失，已保存的项目、结果和缓存仍保留。启动器复用固定端口与本项目记录，不自动结束游戏或其它服务。

上游升级前必须另建环境，核对API/schema、分组ID、模型、prepared导入和完整结果往返；不直接把浮动版本覆盖当前环境。GPU二进制从已有2.8.0+cu126环境复用不可变库，Python源码与其余依赖独立复制/安装；依赖清单在requirements-lock.txt。

部署记录 `artifacts/milikara/deployment.json` 记载准确备份、包、目标和SHA；`deployment-independent-verification.json` 记录独立复核与ZIP CRC。回滚前正常退出游戏，从该记录的backup目录恢复旧DLL/PDB；新增 `.timing.milikara.tsv` 无需删除，关闭MiliKara开关即可恢复A/B。保留所有原版项目和快照。
