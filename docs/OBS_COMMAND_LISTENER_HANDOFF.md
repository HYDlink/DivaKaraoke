# OBS 退出／重播监听实验交接

日期：2026-11-07。仓库：D:/Work/Projects/VibeCoding/DivaKaraOkeLyrics。

## 本次用户明确要求与下一对话目标

用户愿意开新对话执行真实监听，并给出最小流程：启动或复用游戏，进入普通节奏游戏，不按音符等待自然FAIL；观察它如何进入成绩页；在成绩页按Enter；查看随后菜单，分别选择重试与结束游戏。菜单名称为用户描述，须截图核实实际语义，不把“结束游戏”预先等同关闭整个游戏进程。

下一对话应实际实施有界监听实验，完成证据；不要再次仅讨论需要Ghidra或让用户逐键充当操作员。本对话仅完成交接，没有启动游戏或探针，也没有定位两个指令。

最终要回答三个问题：

1. 游戏接受“退出当前游玩”的函数/分支/状态字段是什么？
2. 游戏接受“重试/重播”的函数/分支/状态字段是什么？能否与退出可靠区分？
3. 自然FAIL到成绩页、成绩页Enter到菜单、菜单确认之间发出哪些真实事件？不能预设成绩页必然发GameResultTask。

先完成监听与定位，不实现整个独立OBS DLL，不改变当前正式录制策略。本轮不需要真的控制OBS录制来证明游戏事件；避免触碰人工录像。命令先于音效属于补充可测项，未测则标未知，不阻塞退出/重播语义判断。

## 用户希望的录制行为

- 打歌：开始演奏后录制；FAIL或正常结束、成绩出现与评分停留都继续录；打开菜单/取消不收尾；确认离开当前曲目才StopRecord。
- 重播：旧录像收尾，等新一轮准备并开始后才启动独立文件，不合并两次尝试。
- PV：自然结束仍按现有PV规则收尾；PV暂停/继续、退出、重播作为另一模式的对照，不把打歌保留评分规则套到PV。
- 独立DLL后仍通过卡拉OK的可选只读桥接取得真实伴奏状态，保留On Vocal/Off Vocal命名；这部分仅保留设计，不在本次监听实验重构。

## 必须先读

本仓库AGENTS.md及启动文档；然后阅读：

- docs/OBS_RESEARCH_TOOLCHAIN.md：实际已核对工具路径、启动结果及参照项目复用方法。
- docs/OBS_STANDALONE_PLAN.md：独立模块、联动与不同模式结束策略；后面的工具链更新已替代先前“缺少可用环境”的判断。
- Source/mod.cpp中的ChangeGameState/LoadSongAudio Hook与签名；Source/globals.h；Source/managers/obs_session.h、obs_manager.cpp。

参照项目只读使用：D:/Work/Projects/VibeCoding/DivaResearcher/DivaInGameSearch。读其AGENTS.md、docs/research/AUTOMATED_PAGE_EXPERIMENTS.md、docs/GAME_SCREENSHOT_GUIDE.md；需要静态定位时参考docs/research/PAGE_STATE_MAPPING.md、SONG_RECOMMENDED_MODULES.md。不要修改或清理该项目，更不能把其服装/自定义页面枚举当本次成绩/暂停菜单的事实。

开始运行前按当前会话的reverse-engineer-anything及computer-use相关技能要求执行；复用用户明确指定的AHK与截图流程，不重新折腾另一套不可靠按键。

## 已确认的工具与版本

- Ghidra：D:/Software/ghidra_12.2_PUBLIC。
- JDK：D:/Software/jdk-25/jdk-25.0.5+8/bin/java.exe。
- 直接headless入口：Java主类ghidra.Ghidra，再加载ghidra.app.util.headless.AnalyzeHeadless；类路径Ghidra/Framework/Utility/lib/Utility.jar。不要直接调用没有main方法的ghidra.GhidraLauncher。
- 直接启动需要-Djava.system.class.loader=ghidra.GhidraClassLoader；application.settingsdir、日志、脚本输出放本仓库自己的artifacts子目录。不要用默认Oracle/JAVA_HOME误选JDK。
- 已有Ghidra工程D:/Tools/ghidra-proj/DivaProj.gpr及DivaProj.rep。可只读复用或经安全路径检查创建本仓库隔离副本；不要改共享工程。已有DecompileAt.java、ReferencesAt.java在参照项目artifacts/native-routing-research/ghidra-scripts。
- REA的Ghidra provider期望12.1.x且当前未配置，但本机12.2直接headless可运行；不要再次因这个适配问题宣称不能逆向或要求重装。
- Node：C:/Program Files/nodejs/node.exe。
- Frida17.23.2：%APPDATA%/npm/node_modules/rea-agents/node_modules/frida。使用createRequire从REA包解析，再动态import；本轮已实际加载原生绑定，尚未执行attach。
- AHK2.0.17：%USERPROFILE%/scoop/apps/AutoHotkey-Portable/2.0.17/AutoHotkey64.exe。
- 已验证自然输入脚本：参照项目scripts/research/diva_key.ahk。单PID、唯一窗口、焦点检查，SendEvent扫描码保持150ms并释放；根据本次菜单增加必要的页面守卫，不能盲按Enter。
- 截图：参照项目build/release/NativeCapture.exe。前台GDI客户区或后台PrintWindow，需要打开图片检查；独立工具不需要给游戏写新DLL。
- 实际D3D后缓冲路径：scripts/research/capture_d3d_frame.py和d3d_frame_probe.js。它短暂Hook参照Mod的公开OnFrame，必须适配当前加载Mod和本仓库输出目录，不能原样运行后写参照项目artifacts，更不能把它称为完全无插桩。
- 本机EXE：E:/SteamLibrary/steamapps/common/Hatsune Miku Project DIVA Mega Mix Plus/DivaMegaMix.exe。
- 已核对EXE SHA-256：6f4df714c28515c93b3023e7d6dafa9095dd8835f762d54db1726fb8bc04504d；实际附加时重新核对进程路径/PID/模块身份，不能复用旧堆指针。
- 上轮无目标/无输入工具验证凭据：artifacts/obs-command-research-20261107/toolchain-check/validation.json。启动通过不等于本次实机命令验证完成。

## 实验操作矩阵

先选同一首可正常进入的普通节奏曲，固定本次PVID/难度/模式，不演奏音符，不改HP或FAIL结果。若自动演奏/不失败Mod让实验无法按预期推进，报告实际情况，不擅自停用其他Mod或写HP。

| 轮次 | 自然操作 | 必须采集的区间 | 判定目标 |
| --- | --- | --- | --- |
| A | 进入曲目，不动，等FAIL | 演奏最后几秒→失败过渡→成绩展示 | FAIL到成绩的真实事件，成绩稳定后记录，不猜事件名 |
| A1 | 成绩页停留，再按Enter | Enter前→菜单出现→菜单稳定 | 分清成绩确认与真正退出/重播；此Enter不应直接判离曲 |
| A2 | 菜单选择重试并确认 | 光标选项→游戏接受确认→重载同曲→播放开始 | 重试专属分支/参数；PVID不变也必须证明新一轮 |
| B | 再次自然FAIL，进入相同菜单 | 同样的前置阶段 | 与A保持同曲/同难度，对照排除不同模式造成的差异 |
| B1 | 选择结束游玩/退出本曲并确认 | 确认前→动作被接受→返回实际目标页 | 退出专属分支/参数；与重试区分，核实是否只是返回选曲 |
| C | 可用时打开暂停菜单并取消 | 打开→停留→取消→恢复演奏 | 负例：菜单打开、普通确认/取消不能冒充退出 |
| D | 做一组PV暂停/退出/重播对照 | PV画面→菜单→确认/取消 | 仅在主要打歌链已捕获后补充；不能将节奏观察扩大为PV全部通过 |

每步先截图并独立读回验证当前页面/光标，再发送一次AHK输入并等待实际结果。失败即停、保存现场；不要因为按键进程返回0就认定操作成功。第一轮用户的Enter/菜单顺序只是实验假设，若实际界面顺序不同，以截图与调用时序修正，不连续盲按。

自然FAIL实验不能证明完整打完歌曲的正常成绩路径完全相同。先完成最小目标，再明确报告正常完成、手柄与其它模式尚未覆盖；不要自动扩展成全模式保证。

## 监听与定点逆向要求

1. 从已存在的ChangeGameState、歌曲加载及有界播放快照开始；只记录边界和低频采样，不逐帧同步刷控制台/落盘影响游戏。
2. Source/mod.cpp给出的地址仅是签名定位提示，不直接作为已验证Hook地址；核对当前函数字节、签名唯一性及其它Mod现有跳转链。使用Frida只观察调用，不覆盖原实现、不阻断或重复执行原游戏动作。
3. 记录状态函数的实际参数位置（当前Hook原型为INT64*(a), const char*(state)）、进入/返回时间、线程和少量调用栈。若已有Detours补丁，先核对有效入口和跳转链，不绕过其他Mod的功能。
4. 同一Frida Session持续跨越操作阶段；在宿主日志里写阶段标记和AHK前后时间。不要同时启动另一套探针覆盖或混淆证据。
5. 结合A2和B1调用栈，只围绕确认处理/动作分发的有限候选做Ghidra静态追踪，核对动作枚举、分支和原任务上下文；裸输入轮询本身不是已接受退出/重试指令。
6. 若退出/重播不调用不同状态名，比较语义字段/分发参数与后续路径，不能以“没看到预想事件”断言没有该动作，也不能仅按0/1或菜单索引猜名字。
7. 打歌进入成绩/菜单时PVID可能无效，本次会话身份在进入曲目时保存，并核对后续实际加载；不要读取新菜单的-1覆盖会话。
8. 用正常取消、非目标确认作为负例，核对候选只在游戏接受目标动作时触发；重复同一操作至少一次，记录有证据的稳定性，不宣称跨所有构建稳定。
9. 若静态地址只是运行时跳转桩，按参照项目方法读取实际跳转目的与代码；禁止扫描整个进程堆或从零逆向整套菜单。
10. 最后卸载探针并detach，保留游戏原状，不强制结束游戏。短时截图Hook同样清理。实际启动/导航可能产生游戏自身正常保存，不能承诺绝不触发存档。

## 超时与现场保护

允许等待自然FAIL，但必须设阶段和整轮时间预算，以所选曲长加加载/结果余量为依据。长等待期间持续给用户中文进度；不要一个工具调用阻塞数分钟且不回报。没有看到预期页面时截取一次现场并报告，不盲按、不重新整轮采集来掩盖失败。

沙箱看不到进程/桌面时按现有执行权限机制处理，不更改系统安全设置。新脚本和全部输出放本仓库，保留UTF-8/中文注释/中文控制台输出。若新增Python，最终给符合AGENTS.md分行格式的具体命令。

本次为监听研究，不需要替换正式DLL；如后续确需改正式Mod来暴露诊断，先明确原因、走最小构建，并按既有游戏退出/备份/直接部署/SHA核验约定执行，不热替换正在运行的DLL。

## 交付目录与验收

本仓库新建独立批次目录artifacts/obs-command-listener-<实际日期时间>/，不覆盖上轮initial-check或toolchain-check。至少保留：

- process.json：本轮模块路径/EXE SHA、PID、基址、探针脚本SHA和工具版本。
- events.jsonl：单调时间戳、宿主阶段、状态/命令/调用栈、必要播放快照。
- screenshots/：关键步骤前后PNG；实际打开检查，区分桌面/GDI/D3D来源。
- timeline.md：FAIL、成绩、成绩确认、菜单、重试接受/退出接受、重载/返回的逐步证据。
- findings.json：每个候选函数/分支/参数的观察、推断、未知与负例结果。
- cleanup.json：探针卸载、会话分离是否成功。

正式说明写docs/OBS_COMMAND_EVENTS.md，并更新docs/STATUS.md、PLAN.md和本交接。不要写研究结论到DECISIONS充当日志，也不更新未改动的逐字覆盖表。

验收清单：

- [ ] 真实捕获自然FAIL到成绩页，不把PV已有GameResultTask当打歌证据。
- [ ] 真实捕获成绩Enter到菜单，并用图像确认菜单项。
- [ ] 重试与退出分别存在可定位的命令/分支或明确的字段转移，有前后证据。
- [ ] 菜单取消/普通确认不误触发，两次尝试不混为一次。
- [ ] 说明如何在正式DLL最小接入：事件、模式与会话、触发时机、兼容现有Hook。
- [ ] 未覆盖项和音效先后明确标NOT VERIFIED；不得把静态分析或启动检查称为游戏通过。
- [ ] 所有探针正常卸载并detach，游戏没有被强退。

截至本交接：ENVIRONMENT STARTUP VERIFIED / LISTENER EXPERIMENT NOT STARTED。进入成绩、退出和重播的具体监听入口仍NOT VERIFIED；下一对话负责执行上述实验，不再重复环境准备或实现整个Batch/独立DLL。

## 可直接发给新对话

请读取docs/OBS_COMMAND_LISTENER_HANDOFF.md，按其中用户指定的自然FAIL→成绩→Enter菜单→分别重试/退出流程，复用已验证的Ghidra12.2/JDK25、Frida、AHK和截图工具，实际采集并定位退出当前游玩/重播的已接受指令。你负责受控操作和验证，不让我逐键配合；先完成监听证据与最小接入方案，暂不拆分DLL或改正式OBS行为。