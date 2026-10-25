# 第三版第二轮：从低覆盖反例修复通用算法

2026-10-25。此轮来自用户指出的PV730/PV810和“口型数量接近读音、整首却零覆盖”反馈。没有曲号或句号专用时间规则，没有按字符均分，没有删除正常歌词音节；未使用computer use。

## 本轮结果

309首共11151行中，候选2147行（约19.3%），214首至少一行；**PV065《ハジメテノオト》原版28/28行有时间数据，是唯一全行有数据的曲目；不等于精度全部通过**。可用包含词组代理和显示行尾约束，不能写成214首完整支持。相对安装基线960行，新增1187行，旧960行运行时间、跨度及粒度逐项相同。逐曲数据见coverage.md，对照证据comparison.json，均位于artifacts/v3-iteration-2。

| 曲目 | 旧覆盖 | 本轮 |
|---|---:|---:|
| PV045 Dear | 22/24 | 22/24，成功行保持 |
| PV730 Hello, Worker | 2/37 | 15/37 |
| PV810 ハジメテノオト -X Edition- | 2/30 | 14/30 |
| PV030 えれくとりっく・えんじぇぅ -F2nd Edition- | 0/32 | 12/32 |
| PV227 妄想スケッチ | 0/27 | 8/27 |
| PV221 ネコミミアーカイブ | 0/48 | 6/48 |
| PV094 番凩 -F2nd Edition- | 0/32 | 14/32 |

这些是离线匹配/加载覆盖，新增游戏听感与真实声音误差尚未验收。

## 已修复的共性原因

1. 相同来源范围、相同发音但证据标签不同，以前误当读音歧义；现在按消费范围和假名语义去重，真正不同读音仍拒绝。
2. 同姿态连续参数更新会被误数成多次发音。按本曲跨姿态编码规律产生备选；**原始事件完整匹配优先**，失败后才试合并，保护真实重复发音。第五参数引擎语义未确证，未把600硬解释为权重或收嘴。
3. 全局编号学习保持97%分曲复核门槛，并同时保留原事件与更新候选的严格证据。当前16个全局编号。全库不足的编号可在本曲至少三行完整唯一匹配、每句至少8个已知事件/3类锚点、至少6次证据且无冲突后局部采用；当前9首，不推广其他PV。
4. 多角色不再一律整句拒绝。逐轨完整核对；不同时间的多个匹配轨仍拒绝，不据此重判歌手或音频身份。
5. 60ms内返回原姿态的短暂桥接仅作失败后的备选；只有全部正常音节仍完整对应才用。正文明确的假名可恢复来源happy/puzzle等外来语唱法及独立促音，英语正文仍不擅自按日语拼读。固定假名补证不进入全局编号训练。
6. 相邻两句联合消费全部正常音节，检查首/中/尾边界唯一。可移回被前句误收的下一句预备口型；v3还允许一条持续首口型在字幕换行前开始，原SRT保持。不同句对推导不同时间、不同轨或不同边界时回退，不选任意最优路径。

PV227多句原始口型比字幕早约47ms，旧硬分桶恰好少本句首事件、多下一句首事件；PV030/PV221也存在不同幅度的提前。该原因通过相邻完整读音验证，**不是给所有歌曲统一减47ms**。文件保存整数毫秒，原始0.01ms留审计；口型代理与发声误差仍不同。

## 验证与边界

Python验证语义去重、真实发音不吞、未知编号三句/冲突拒绝、Dear严格13/合组22及安装保护。生产C++验证v1/v2兼容、v3正文/Ruby提前首音、显示窗保持与显示开始已部分推进，并拒绝旧协议新标签、超过1000ms、未标记提前、提前段已经结束等文件。全309份/2147行生产加载及62首歌手/生命周期回归通过。

生产DX11离屏回放使用本机字体和配置；PV730/PV810/PV094/PV227分别覆盖新增数据，1080p和4K。PV730/PV094停顿内两帧逐像素一致，停顿后继续推进；已读取PNG检查正文/Ruby。冷启动字体构建有峰值，不把离屏平均时间当成游戏性能上限。没有游戏操作、真人声音边界或全部PV画面验收。

PV253原版LOL仍0/43；PV811 X版出现8/43候选、PV728 erase or zero出现10/62候选，**仍未验证这些片段的实际演唱/音频身份**，不能因新增候选就推翻用户指出的无关口型边界。PV420等仍为0，PV631仅1/24；数量接近只是排查优先级，不足以保证内容对应。

## 继续迭代的入口

compare_character_timing.py逐行阻断旧成功结果回退/变时，并按“零/低覆盖且单轨事件数量接近普通元音数量”的未解行数排序，避免多角色或连续更新把总口型数抬高。下一批按comparison.json里的低覆盖优先复核逐首查完整编号族、读音差异和更长连续段；不要通过放宽类别或删除音节抬高覆盖。英语需可靠发音链及独立补证，当前未完成；无MOUTH_ANIM也不能断言画面无口型，可能来自其他动画路径。

以下命令在项目根目录Git Bash执行，均可离线复现：

```bash
python scripts/learn_mouth_profiles.py \
  --cache-dir artifacts/v3-iteration-2/export/cache \
  --output-file artifacts/v3-iteration-2/export/cache/mouth-profiles.json

python scripts/export_lyrics.py \
  --output-dir artifacts/v3-iteration-2/export \
  --rebuild-timing-only \
  --timing-all \
  --allow-mouth-proxy \
  --allow-group-proxy

python scripts/compare_character_timing.py \
  --baseline-dir artifacts/v3-library/export/cache \
  --candidate-dir artifacts/v3-iteration-2/export/cache \
  --output-file artifacts/v3-iteration-2/comparison.json

python scripts/audit_adjacent_mouth_boundaries.py \
  --cache-dir artifacts/v3-iteration-2/export/cache \
  --output-file artifacts/v3-iteration-2/adjacent-boundaries.json
```

生产加载回归：`tools\build_lyric_playlist_regression.cmd artifacts\v3-iteration-2\export\cache`。协议以CHARACTER_TIMING_FORMAT.md为准；备份、包和SHA以本轮deployment.json为准。
