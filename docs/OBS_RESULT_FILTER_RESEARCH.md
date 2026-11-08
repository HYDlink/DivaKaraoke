# OBS成绩筛选来源与证据

日期：2026-11-07。本轮不把其它Mod的实机声称当成本机已验证结果。

| 来源 | 实际取得 | 可证实范围 | 未证实范围 |
| --- | --- | --- | --- |
| PlayRecord，DMA post/142 | 官方说明及117.7KB发布包，包实为RAR；只含config.toml和DLL，无源码，未加载DLL | 结果画面可输出评级、判定数、Combo和分数；说明评级0 NOT CLEAR、1 CHEAP、2 STANDARD至5 PERFECT，排除PV/训练等 | 具体Hook、偏移、Retry/退出指令，本轮未从二进制反编译其实现 |
| MultiDiva2 | 固定3bee0215384c01b07d115fc8f752a55317c2bdec的memory.h/cpp、hooks/session、re-notes | 原生stage getter、结果字段和结果任务通知的公开实现；明确冻结结果以免后续读实时数据；文档声称对HUD核验 | 不能把其作者的实机声称当成本机通关验证；它的模式切换不等同退出确认命令 |
| score-mm | GitHub网页缓存的src/dllmain.cpp与Unlicense可读；当前API/raw获取404，未伪造固定提交 | CheckHitState返回枚举COOL/FINE/SAFE/BAD/WRONG/MISS，另有时差Hook | 实现过滤滑条/链和部分判定，不是完整最终F0计数器；本轮没有安装这些Hook或声称本机签名已验证 |
| 本项目相邻监听 | OBS_COMMAND_EVENTS.md与截图/events.jsonl | PV42 HARD自然FAIL→STAGE_RESULT_SWITCH→GameResultTask→SEL_SPR_PV；退出回PVsel；Retry会重载歌曲，可能无新状态 | 正常通关、菜单取消、命令级入口和SE时序仍不扩大结论 |

## 本机只读核对

Frida证据ev_e4860223b59dd1917997ccd53f73fc328ca7c1ec4f2147929cc3777647ef87fb：当前处于菜单，stage索引0、PVID=-1、分数=-1，getter八字节为48 8D 05 E9 78 2D 01 C3，与候选全局位置相符。探针清理无错误。它仅证明getter和无效菜单读回，不证明正常通关结算数正确。模块身份来自单独核对的EXE SHA，而非该Frida证据自动认证。

## 实现依据

只在EXE SHA-256为6f4df714c28515c93b3023e7d6dafa9095dd8835f762d54db1726fb8bc04504d时开放成绩读取。stage root RVA=0x16E2B90，索引+8、entry起点+0x30、步长0x6A8；entry的PVID+0x2C/难度+0x34/版本+0x38必须与本次attempt匹配。评级+0x140、五判定数+0x170、最大Combo+0x198、分数+0x1A4来自上述固定源码的事实布局。未知/不可读/不匹配/矛盾结果进入待检查，不套其他版本偏移。

没有复制PlayRecord DLL或安装MultiDiva2/score-mm，没有复制其网络、主动游戏控制或Hook实现。录制策略和账本为本项目实现。score-mm只作为实时判定研究参考；可选实时断Combo提前停止未开放，最小版以最终结算为准。

## 原始来源

- PlayRecord：https://divamodarchive.com/post/142
- MultiDiva2 memory：https://github.com/lkat7/MultiDiva2/blob/3bee0215384c01b07d115fc8f752a55317c2bdec/client/src/game/memory.h
- MultiDiva2 hooks：https://github.com/lkat7/MultiDiva2/blob/3bee0215384c01b07d115fc8f752a55317c2bdec/client/src/game/hooks.cpp
- MultiDiva2结果冻结：https://github.com/lkat7/MultiDiva2/blob/3bee0215384c01b07d115fc8f752a55317c2bdec/client/src/game/session.cpp
- score-mm：https://github.com/vixen256/score-mm/blob/master/src/dllmain.cpp（原BroGamer4256地址重定向；仅网页缓存可读，当前API不可取）

本地研究材料artifacts/obs-filter-research，私有配置单独在obs-filter-private，严禁进入公开ZIP。实现和各阶段验证口径见OBS_RESULT_FILTER_IMPLEMENTATION.md及最终validation/deployment凭据。