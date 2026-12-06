2026-11-22 PV弃片保留策略与面板分组布局已部署（备份obs-recorder-20261122-004645，51份SHA一致、2140份用户数据保持，DLL SHA-256：`68A0CA71B6B3C0121A50D7EEC3B439EA92F0F75699A913EA35EC23CD4BDEB4B5`）：新增 `pv_retention_policy`（0=全部保留、1=仅手动退出视为弃片[切歌保留]、2=仅播完整首保留[任何中断视为弃片]），支持单曲 `GameResultTask` 与播放列表尾奏停钟（`>=200ms`）自然播完识别、手动切歌与手动暂停退出区分；“弃片处理方式”上移至公共设置对PV和游戏共同生效；PV与游戏设置分别收入独立分组框。构建、DX11离屏读图、C++会话回归、Python 15项+27组两轮全部通过；真实游戏内 UI 与 PV/播放列表实录效果 `IN-GAME VERIFICATION REQUIRED`，请用户在桌面双击 `tools\start_obs_helper.cmd` 后开启游戏验收。

2026-11-08 DivaObsRecorder v1.0.0 已发布：HYDlink/DivaKaraoke Release obs-recorder-v1.0.0（未设为Latest，卡拉OK v0.2.1仍为Latest），附件DivaObsRecorder-v1.0.0.zip 448KB，回下载哈希一致；包内含精简《安装与配置教程.md》与AGENT_INSTALL.md（给AI助手的逐项检查说明），已扫描无私有配置/日志/PDB/本机路径。发布页注明与旧版卡拉OK v0.2.1同时启用可能安全停用。本地提交444e98c（全部改动快照）、03b0165（仅打包开关与公开说明清理）；开发分支未推送。精确精修提前量默认改为0.2秒，可用obs-helper.json的refine_lead_seconds设0~1秒。本机安装仍是上一版，需游戏退出后部署（发布时用户在游戏中）。视频提纲已删除。
2026-11-08 重试精确切分已部署（备份obs-recorder-20261108-140427，50份SHA一致）：面板新增“重试切分：快速/精确（离开曲目后精修）”与“不录制时在游戏内显示精修进度”（默认开）；v6协议30字段末尾带精修开关，回复带剩余段数。精修只在无录制时逐段进行，新一首开录时NtSuspendProcess挂起ffmpeg、停录后原地继续；按源格式选nvenc/qsv/amf/软件编码，NVENC p4 qp20。实测真实重试录像109秒精修13.1秒（8.3倍实时），PSNR 45.6dB、SSIM 0.992，文件为原片88%。真实OBS端到端：精修中挂起2秒后继续，裁掉0.70秒与预期一致，视频0/音频0.005秒起同步。修正：-ss在输入前时直接拷贝的音频不随视频裁掉（视频0.68s起），改为输入之后；核对收紧为时长误差0.15秒且音视频起点在0.05秒内。Python 15项/23组（含真实ffmpeg精修带音轨）、C++回归、DLL构建通过。面板与左下角提示的游戏内显示 IN-GAME VERIFICATION REQUIRED；需用户桌面双击启动器。
2026-11-08 重试续录已部署（备份obs-recorder-20261108-133354，50份SHA一致）：停后立开实测OBS自身约350ms空档（停止约270ms、开始约94ms，助手请求可忽略），重试新局开头必丢。OBS 33手动分割在下一关键帧才切（4.78s请求、8.38s切开）且中途改模板不生效，放弃。改为：仅同曲重试时，有ffmpeg则不停录，记GetRecordStatus.outputDuration为切点，新局接上同一录像；离开/换歌/5秒无新局才停录一次，后台ffmpeg无损切分（实测275MB 1.6秒），新局从切点前0.3秒前的关键帧起、上一局延到切点后0.3秒，逐局按结果命名归档；手动停止按头局临时名照样切；无ffmpeg退回停后立开。游戏侧取消结算不合格提前停录（离开时停、重试时续录）。等待轮询50→10ms并记录切换耗时。验证：Python 15项/21组（含续录、超时、续录中手动停）、C++回归、DLL构建；真实OBS+ffmpeg端到端开录/停录各1次、续录0ms、两段命名正确无残留。教程加ffmpeg可选与OBS关键帧间隔1秒。游戏内实测 IN-GAME VERIFICATION REQUIRED；需用户桌面双击启动器。
2026-11-08 临时名唯一性（已部署，备份obs-recorder-20261108-130809，50份SHA一致；账本两条旧review已标discarded，备份obs-attempts.before-fix.json，无可误配的未收尾记录；上一版13:03–13:07实测重试归[重试]、通关[STANDARD]、无释放归属记录）：用户质疑「曲名 [录制中]」是否唯一。核实有漏洞：只在开录时对磁盘查重，账本中未收尾旧局（如PV6303、PV7723两条review记录）记的同名临时名在文件移走后会被新局重用，按名收尾可能匹配到旧局。改为「曲名 [录制中-8位随机十六进制]」，并避开磁盘已有与账本未收尾记录用过的名字；新增同曲两局临时名不同的回归，Python 15项/18组通过。待游戏退出：部署、停旧助手，并把两条已人工归档的review记录在账本标为discarded（脚本artifacts/obs-policy-all/fix_ledger.py，先备份）。
2026-11-08 录制归属系统性修复（已部署，备份obs-recorder-20261108-125526）：12:27与12:44两次卡「录制中」同属一类——助手靠轮询outputActive与停止事件计数推断归属，在OBS异步启动/停止过渡期必然误判（12:44为StartRecord后约150ms查询仍未录，OBS日志证实），误判后录像无主、不停不改名。修复三层：①开始后确认OBS真正在录才建立归属基线，停止后等已停止事件被消费；②已停止事件携带的outputPath与某局唯一临时名一致时，无论谁停止都按该局已知结果收尾，失去归属后继续记录本局进展；③FakeObs模拟异步启动/迟到事件/人工停止。验证：Python 15项/17组；新测试在旧助手上复现失败、新助手通过；真实OBS停后立开+即时心跳，旧助手复现丢归属并遗留在录、新助手两轮10组通过；真实OBS人工停止按名收尾为[待检查]通过。两份卡住录像已按真实结果移入OBS弃片（私の時間 [NOT CLEAR]、恋はきっと急上昇☆…[退出]）；本轮测试短片移至artifacts/obs-policy-all/real-obs-clips。游戏由代理按用户授权关闭（跨会话只能强制结束）。旧助手已停止，需用户在桌面双击启动器。游戏内实测仍 IN-GAME VERIFICATION REQUIRED。
2026-11-08 卡在录制中修复（已部署，备份obs-recorder-20261108-123800，50份SHA一致；助手需用户在桌面重开，游戏内重试后自动停录与NOT CLEAR命名 IN-GAME VERIFICATION REQUIRED）：私の時間 重试后立刻开新局，上一局OBS已停止事件晚于状态查询到达，被记作人工停止，助手开局即释放归属，结算时不停录、不改名（用户手动停）。修复：停录后等本次已停止事件被消费再开下一局；释放归属时写原因到obs-recordings.log。新增迟到事件回归，旧助手复现失败、新助手通过。通关判定：结算读回评级2、达成率6698、通关线7000，确认评级字段只是档位；改为达成率≥通关线才算通关，未到线记NOT CLEAR（后缀[NOT CLEAR]）。Python 16组/14项、C++会话回归、录制DLL构建通过。
2026-11-08 实机问题（已部署，备份obs-recorder-20261108-122606，50份SHA一致；助手需用户在桌面重开）：Love Trial EXTREME实际NOT CLEAR（用户称未到70%），+0x140读回评级2（STANDARD），在通关条件下被保留并标[正常结束]。曲名与录制中占位名本局实测正常。结算后stage槽被清零，无法事后核对。改动：后缀改为大写实际评级CHEAP/STANDARD/GREAT/EXCELLENT/PERFECT/FAILED、0-FINE；同时读+0x1A8达成率与+0x4C通关线，到线与否与评级≥2矛盾时成绩判无效进待检查；每局写「结算读回」日志。Python 16组/13项、C++会话回归、录制DLL构建通过。评级字段语义仍待下一局对照结果画面核实。
2026-11-08 事故：部署后在SSH里用WMI重启助手，助手落在会话0，游戏（会话1）连不上并显示助手未运行，用户双击启动器又因管道名被占报错。已结束会话0助手。规则：SSH里只能停止助手，不得启动；部署后由用户在桌面双击start_obs_helper.cmd；SSH里的管道探测在会话0，不能证明游戏可连通。
2026-11-08 保留条件改名并新增全部保留，已部署：下拉按从宽到严为 全部保留（含失败/退出/重试）、打完整首（含未通关）、通关、FC、零FINE，下方随选项显示保留/丢弃说明，全部保留时隐藏弃片方式。配置沿用旧编号（0打完整首…3F0），新增4=全部保留，旧配置含义不变；C++评估/会话、Helper合同与筛选同步。Python 16组/13项、C++会话回归（含全部保留FAILED/退出）、录制DLL构建通过；50份SHA一致、2140份用户数据保持，备份obs-recorder-20261108-120123，新助手36540管道就绪。教程/使用说明/视频提纲已同步。面板显示与全部保留实际成片 IN-GAME VERIFICATION REQUIRED。
2026-11-08 OBS命名修复与玩家教程已部署：独立模式曲名为空的根因是录制DLL等待画面签名只取前50字节，当前exe命中15处取错构造器；改用卡拉OK同一完整签名（仅1处）。游戏占位名改为「曲名 [录制中]」不再带uuid。新增玩家教程docs/OBS_RECORDER_SETUP.md（安装为安装与配置教程.md）与视频分镜OBS_RECORDER_VIDEO_OUTLINE.md；部署脚本不再给卡拉OK装转发启动器，并将卡拉OK目录拆分前OBS残留（助手/连接配置/obs_runtime/日志，66份）校验备份后移出；脚本加BOM可用powershell 5运行。Python 15组/13项回归、录制DLL构建通过，50份SHA一致、2140份用户数据保持，备份obs-recorder-20261108-113526与-114201，新助手40804管道就绪。独立模式曲名、录制中占位名 IN-GAME VERIFICATION REQUIRED。

2026-11-08 名称与体积修复已完成：正式名称经发布资料核实为DivaKaraoke，安装目录/DLL/管理器与加载器列表/字体路径已迁移。4486份文件独立核验；新名双DLL及双输入链回归通过。OBS 8.28MiB中6.77MiB为PDB，已备份移出运行目录，现为1.51MiB，DLL本身0.66MiB。统一部署50份SHA通过、2140份配置/歌词/字体/布局保持。完整迁移备份karaoke-rename-20261108-112051，部署备份obs-recorder-20261108-112257；凭据artifacts/karaoke-name-restore/independent-verification.json。管理器已恢复打开；当前游戏未启动，改名后的游戏运行仍待验收。旧安装路径只属历史，不得重新创建MMFreeLyrics主模块。
# OBS 开发短交接（2026-11-08）

## 最新任务：恢复正式名称及OBS体积排查

用户指出卡拉OK早已在另一发布工作区改名。实际核实发布README/config/INSTALL为DivaKaraoke/DivaKaraoke.dll，不能使用先前推断的DivaKaraOke。正式名称构建和新名字的双DLL/双窗口链联动已通过；迁移脚本tools/rename_karaoke_mod.ps1会先完整备份，整体迁移旧目录，改加载器/管理器列表与字体绝对路径，逐文件核验；当前迁移进行中，未完成前不得标交付。

OBS原目录8.28MiB：PDB6.77MiB，DLL0.66MiB，其余为助手/缓存/日志等；不是合并卡拉OK。部署脚本已不再安装OBS PDB，现存PDB将备份校验后移出Mod目录，调试信息仍保留。正常关闭了管理器以防写回旧名，结束后须按artifacts/karaoke-name-restore/manager-state.json恢复打开。下方均为此前部署历史，最终需补本轮迁移/部署/大小实测凭据。

## 最新任务完成部署：是否录制加载画面

用户已澄清指加载页面，不是菜单。已实现共用“录制加载画面”勾选，位于PV/游戏两个勾选前、默认关闭并自动保存；加载→播放同attempt，重开无加载页仍建新录像，等待播放后固定真实标题/伴奏。v5为29字段，Helper兼容旧协议。生产C++新增两模式加载/重试回归、Python15组及v5三模式真实管道、双链顺序实际点新勾选落盘通过。计划证据OBS_RECORDING_START_PLAN.md；产物obs-loading-recording。

已统一备份/部署：51份SHA一致，2140份用户数据/布局保持，44份公开包逐项核验。备份obs-recorder-20261108-110654；凭据obs-filter-delivery/deployment-independent-verification.json与obs-loading-recording/validation.json。部署时游戏/OBS均未运行，旧助手3668已安全结束，新助手1536隐藏启动，安装后v5禁用快照确认通过。OBS当前未启动，未做本版真实OBS录像；加载画面首帧/实际成片仍待用户开启OBS与游戏验收，不承诺帧精确同步，不新增Hook。下一步只需游戏内测试勾选/不勾选、加载取消、重开无加载页，不重复部署。

## 最新热修：窗口链顺序导致点击被截断

用户部署后报告点击录制区后无响应，并要求默认左上角；随后确认游戏关闭，要求修好直接替换。已修正为宿主显式回调投递消息，再决定消费；联装RecorderWindow不再自己消费，避免宿主在外层时饿死内层。松键同步通知宿主，避免跨面板拖拽残留。首次默认左上角；已有位置保留，新增“移到左上角”自动保存。两个DLL构建及宿主外层/录制外层两种真实窗口链组合回归通过，连续两次点击与自动保存均验证，默认左上截图已查看。产物artifacts/obs-input-routing。

现已备份并直接部署：51份安装SHA一致、2140份用户配置/歌词/字体/布局保持，44份公开包内容独立核验通过。备份obs-recorder-20261108-103639；凭据artifacts/obs-filter-delivery/deployment-independent-verification.json，组合验证artifacts/obs-input-routing/validation.json。助手源码未变，原进程3668保持；游戏未启动，实际游戏效果仍待验收。此段优先于下方上一版部署状态；不要把此前单模块消息测试当成本次组合验证。

## 当前版本：交互、自动保存及结果命名（已部署）

用户最新明确游戏已关闭并要求直接部署，已撤销此前先不部署的约束。本版已备份并部署：51份文件SHA一致、2139份用户配置/歌词/字体保持；公开包44份独立内容核验通过，无密码/日志/PDB/个人布局。备份artifacts/deployment-backups/obs-recorder-20261108-102142；最新凭据artifacts/obs-filter-delivery/deployment-independent-verification.json。新版助手PID3668仅供追溯，已隐藏启动，安装后v4管道确认通过；未启动游戏，实际游戏输入/成绩/成片仍待验收。

最新范围：修复点击穿透，首次位置避让宿主窗口、之后自动记忆；所有录制设置操作后自动保存，不再依赖保存按钮；游戏按实际结果命名，独立PV不加Vocal后缀，只有卡拉OK联动PV才标原声/伴奏。未确认归属/异常始终待检查，不猜成绩，不操作人工录像。

交互两个DLL已构建，隔离真实WndProc点击/滚轮/越界松键/外部放行与布局保存恢复通过（artifacts/obs-filter-build/ui/输入布局修复）。新增只读工具边界及输入归属扩展接口；宿主复用已有GetInputState，独立运行复用同一签名隔离输入。该版本已部署，游戏实际效果待验收。窗口独立布局文件obs-window.ini已加入升级保护规则。

上述追加已实现：C++冻结终止原因，v4协议28字段显式携带命名模式/终止原因；Helper保留v1/v2/v3输入兼容。游戏先用本局唯一临时名，StopRecord返回outputPath并封装完成/归属校验后，按实际0-fine、PERFECT、正常结束、FAILED、退出、重试或待检查无覆盖重命名。结果页Retry仍以旧局成绩优先，不把FC策略当成绩。配置原子替换自动保存，测试连接只执行不保存计数。13项旧Helper、12组新筛选/命名/碰撞/真实管道、C++会话与真实DX11开关点击后自动落盘通过；另一次加载确认独立布局恢复，截图artifacts/obs-filter-build/ui/自动保存与结果命名。构建测试凭据artifacts/obs-interaction-candidate/validation.json，部署汇总artifacts/obs-filter-delivery/validation.json。本轮部署完成，不要无故重复替换；下一步原生游戏成绩、游戏内防穿透和新命名成片验收。

重名调查：前一部署版prepare_filename会扫描输出目录全部扩展名并加入进程内reserved，主动生成(2)；本候选已移除历史reserved占位。OBS30.1.2自己的FindBestFilename同样在关闭覆盖时添加(2)。不是无法检测文件。OBS主源UI/obs-app.cpp L1945–1971/L2048–2079。正式结果名只在目标已占用时编号；保留原文件并记录最终路径。

## 历史：加载注册修复与前一版部署

用户此前发现Ctrl+G只有卡拉OK；进程确认录制DLL未加载，原因是遗漏游戏根priority注册。修正脚本并部署，在MMFreeLyrics后加入DivaObsRecorder，其它加载配置保持。51份文件SHA一致、2139份用户数据保持；备份obs-recorder-20261108-002317，凭据artifacts/obs-filter-delivery/deployment-independent-verification.json。用户随后已重启并确认面板出现，继而报告穿透/位置问题；不要重复调查缺失模块。下方旧部署数字及26字段协议均为历史检查点。

这是当前 OBS 工作的续接入口；较早文档中的“仅草稿”“25字段”“无永久删除”已过时。用户要求写交接后继续工作，未取消任务。

- 范围与计划：[完整实施计划](OBS_RESULT_FILTER_IMPLEMENTATION.md)；来源口径：[研究记录](OBS_RESULT_FILTER_RESEARCH.md)；用户说明：[使用说明](OBS_RECORDER_README.md)。独立 DLL、卡拉OK只读桥接、按 attempt_id 四策略筛选已实现，已部署并独立核验。
- 已验证的上一版：两个 DLL 构建、旧13项 Helper、新8组筛选/真实临时文件/Windows管道、C++会话回归、双DLL ABI及真实DX11中文面板。真实OBS五组隔离成绩短片见 `artifacts/obs-filter-real-obs/validation.json`；它不是游戏FC/F0实测。构建与截图见 `artifacts/obs-filter-build/`。
- 最新追加已通过回归：游戏录制下显示“弃片处理方式”下拉框（默认移入弃片文件夹，可选直接删除）；开局冻结选择。最终结果已明确不合格即停录，合格保留成绩展示。OBS没有取消并丢弃接口，仍须 StopRecord→outputPath→封装完成→校验→处理。未知归属/异常永远待检查。
- 源码入口：`Source/recorder/recorder.cpp`、`Source/recording_bridge.{h,cpp}`、`Source/managers/obs_{manager,session,attempt,native_score}.*`、`tools/obs_{helper,attempts}.py`。v3协议26字段，末尾为 discardAction；管道样本已同步，新增删除/失败不删/恢复测试。
- 下一步是游戏内验收：独立/联装实际启动、Ctrl+G输入链、自然FAIL与普通通关的原生成绩读回、结果页Retry及成片首尾。真实FC/F0仍未实打验证；不要求用户打出，可继续使用隔离回归验证筛选逻辑。当前不能声称完整游戏验收通过。
- 部署授权已有：可正常关闭游戏并部署，不需再问。游戏已正常关闭，旧Helper已停止，OBS仍开；操作前重新查询进程及录制状态。私有连接配置仅在 `artifacts/obs-filter-private/obs-helper.json`，绝不能打印密码或放公开包。旧游戏目录OBS配置缺失，新默认开关关闭。保留用户歌词/字体/其它配置。
- 安全边界：只处理本Mod成功启动且outputPath确认的文件；不得操作人工录像。实时判定断连早停未开放，原生成绩适配仍需实际游戏验证。工作树大量其它任务修改，禁止回退。构建、部署、游戏验收是三种不同状态。

## 本次续接进度

最终两个DLL构建、13项旧Helper、9组新筛选/真实文件/Windows管道、C++会话、歌词/歌手/时间缓存回归全部通过。最新DX11中文面板两状态重跑，已检查游戏开启画面，两个下拉显示正常；真实OBS当前空闲。

已部署51份文件并独立核SHA，2136份用户数据保持，公开包44份文件内容核验通过，无密码/日志/PDB。备份 `artifacts/deployment-backups/obs-recorder-20261108-001633`；安装清单与独立凭据 `artifacts/obs-filter-delivery/deployment.json`、`deployment-independent-verification.json`；公开包 `DivaObsRecorder.zip`。新助手PID42128仅供追溯，已隐藏启动且安装后管道回复“Helper就绪”；所有自动录制开关默认关闭，游戏未重启。后续操作先核进程，不多开助手。汇总凭据见同目录 `validation.json`。
