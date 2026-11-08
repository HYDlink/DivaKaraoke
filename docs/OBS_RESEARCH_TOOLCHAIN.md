# OBS 指令研究：复用本机 Ghidra、Frida、AHK 与截图

日期：2026-11-07。用户指定参照项目：D:/Work/Projects/VibeCoding/DivaResearcher/DivaInGameSearch。本轮只读检查其文档、源码、历史日志与工具，运行无目标/无输入的启动测试；所有新增日志保存在本项目artifacts/obs-command-research-20261107/toolchain-check。没有修改参照项目、全局Java/REA配置或游戏，没有附加Frida、发送游戏按键、截图新画面或执行退出/重播。

## 修正前次环境判断

本机已有完整研究工具链。此前“REA原生提供者未配置”是该MCP进程的接入状态，不能推导为本机没有Ghidra、Frida或不能继续逆向。DivaInGameSearch也记录了相同问题，并已使用直接启动Ghidra和现有Frida运行时的方法完成研究，无需重装一套工具。

REA 6.7.0的诊断要求Ghidra 12.1.x；用户现有版本是12.2，因此不直接把其路径写入REA配置并宣称兼容。优先复用另一个项目已验证的独立headless路径，Frida也可复用已有Node绑定。版本适配REA本身不属于本次退出/重播定位的前提。

## 本轮启动检查

| 工具 | 实际路径/入口 | 本轮验证口径 |
| --- | --- | --- |
| Ghidra 12.2 | D:/Software/ghidra_12.2_PUBLIC | application.properties确认版本；headless实际运行至使用说明，无分析目标，返回1为缺少目标参数 |
| JDK 25.0.5+8 | D:/Software/jdk-25/jdk-25.0.5+8/bin/java.exe | java -version实际通过；不使用当前默认Oracle/JAVA_HOME替代此已知JDK |
| Ghidra原生反编译器 | Ghidra/Features/Decompiler/os/win_x86_64/decompile.exe | 文件存在；同构建历史反编译日志可读，本轮未反编译退出/重播函数 |
| Frida 17.23.2 | %APPDATA%/npm/node_modules/rea-agents/node_modules/frida | 用现有Node运行时实际import成功，原生attach接口可用；未执行attach |
| Node | C:/Program Files/nodejs/node.exe | 实际执行上述Frida加载测试 |
| AutoHotkey 2.0.17 | %USERPROFILE%/scoop/apps/AutoHotkey-Portable/2.0.17/AutoHotkey64.exe | 文件版本核对，实际启动现有diva_key.ahk，无参数返回1并输出中文保护提示；未发送按键 |
| NativeCapture | 参照项目build/release/NativeCapture.exe | 实际启动无参数返回2并输出中文用法；未枚举或截图游戏窗口 |

Ghidra直启的主类是ghidra.Ghidra，再由它加载ghidra.app.util.headless.AnalyzeHeadless；不是直接执行没有main方法的ghidra.GhidraLauncher。使用本项目独立application.settingsdir保存工具状态，不写参照项目或全局Java选择文件。已保留成功启动日志；无目标启动不等于退出/重播反编译通过。

## 可复用的现有工作流

参照项目文档：

- docs/research/AUTOMATED_PAGE_EXPERIMENTS.md：AHK、单一Frida Session、前置条件、逐步断言、截图与清理；历史minimal/full批次通过。
- docs/research/OUTER_NATIVE_ROUTING_VERIFIED.md：后续14阶段原生导航与读回验证，不能只读早期文档中的未完成结论。
- docs/GAME_SCREENSHOT_GUIDE.md：NativeCapture的GDI/PrintWindow与后来的实际D3D11后缓冲采集。
- docs/research/SONG_RECOMMENDED_MODULES.md：明确已绕开未配置的REA Ghidra provider，用12.2/JDK25和只读数据库完成静态分析；pv-lookup-static-direct.log末尾有反编译内容和Discarding changes记录。

已核对存在：

- D:/Tools/ghidra-proj/DivaProj.gpr及DivaProj.rep：已导入工程，避免重新对402MB EXE全量分析；后续应只读使用或在本项目创建隔离工作副本，不修改共享数据库。
- artifacts/native-routing-research/ghidra-scripts/DecompileAt.java、ReferencesAt.java：按已知地址定点反汇编/建函数/反编译或引用检查。
- scripts/research/frida_page_worker.mjs：从REA npm包加载Frida，整轮只保留一会话，结束卸载/分离；支持附加探针。只读脚本和会主动调用/修改状态的扩展必须区分，不能因worker相同就都称只读。
- scripts/research/diva_key.ahk：目标进程/唯一窗口/焦点守卫，SendEvent扫描码保持150ms并释放。
- scripts/research/run_page_experiment.py：带来源条件、超时、阶段验证、截图和停止清理的编排。
- scripts/research/desktop_bridge.ps1：用于会话0到用户桌面的固定动作桥接；当前工具在本机桌面运行时不默认启动新桥接。
- build/release/NativeCapture.exe：前台GDI客户区/后台PrintWindow，受遮挡及目标渲染行为影响，必须检查图像。
- scripts/research/capture_d3d_frame.py、d3d_frame_probe.js：从DivaInGameSearch的公开OnFrame拷贝一帧真实D3D后缓冲；短暂Hook和COM读回并非“完全不插桩”。脚本强制输出到参照项目artifacts，复用于本项目前必须适配输出根和帧回调目标，不能直接写入另一个项目。
- artifacts/native-routing-research/20261031/full-02/result.json：历史流程通过与Frida已分离的结果仍存在。本轮未找到该日期目录下PNG，不能声称本轮重新打开复核过历史截图；文档中的历史图像验收和现存报告需分开表述。

参照项目和本机游戏研究使用同一EXE SHA-256：6f4df714c28515c93b3023e7d6dafa9095dd8835f762d54db1726fb8bc04504d。历史证据可帮助定位，当前进程指针/PID仍需每次重新取得。

## 接下来用于退出/重播的范围

直接复用已有工具，不再等待REA provider配置。新增工作仅限：查找游戏接受退出当前游玩/重播的命令分支；用一份定向Frida探针记录调用和顺序；AHK执行经过界面守卫的确认/取消；截图和独立字段验证。现有选曲/服装页流程不直接当作退出/重播已验证。

真实实验应一次只有一个探针会话、每步先判断当前画面；菜单取消不得收尾，评分出现不得结束打歌，确认退出才收尾，重播旧文件收尾后建立新会话。不得复用历史堆指针、通过盲按演奏或更改别的Mod/存档来凑结果。只用现有工具完成所需实验；工具和开发机路径不进入最终独立录制DLL。

当前结论：本机工具存在且启动/绑定加载已验证，跨项目历史工作流有证据；退出/重播处理函数和音效顺序仍NOT VERIFIED。环境障碍已收敛为REA适配差异，可用直接驱动路径继续静态研究。