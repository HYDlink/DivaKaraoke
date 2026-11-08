
2026-11-08 名称与体积修复已完成：正式名称经发布资料核实为DivaKaraoke，安装目录/DLL/管理器与加载器列表/字体路径已迁移。4486份文件独立核验；新名双DLL及双输入链回归通过。OBS 8.28MiB中6.77MiB为PDB，已备份移出运行目录，现为1.51MiB，DLL本身0.66MiB。统一部署50份SHA通过、2140份配置/歌词/字体/布局保持。完整迁移备份karaoke-rename-20261108-112051，部署备份obs-recorder-20261108-112257；凭据artifacts/karaoke-name-restore/independent-verification.json。管理器已恢复打开；当前游戏未启动，改名后的游戏运行仍待验收。旧安装路径只属历史，不得重新创建MMFreeLyrics主模块。
2026-11-08 OBS：已完成独立DLL、卡拉OK桥接、四策略与可选弃片删除，并备份/部署。13项旧Helper、9组新筛选、C++会话、歌词回归、双DLL/DX11面板通过；51份安装SHA一致、2136份用户数据保持、公开包44份核验通过。新版助手已启动并确认管道可连通，自动录制默认关闭。游戏内原生成绩/独立及联装/成片仍 IN-GAME VERIFICATION REQUIRED。续接：[OBS 开发短交接](OBS_ACTIVE_HANDOFF.md)。

# 当前交接：第三版逐字对齐通用迭代

最新OBS加载画面选项已部署：共用勾选位于PV/游戏之前、默认关闭且自动保存，重开无加载页也建新录像。v5/29字段，新助手1536已启动并确认管道；部署51份SHA、2140份保护数据通过，备份obs-recorder-20261108-110654。OBS当前未开，实机成片待验收，权威入口docs/OBS_ACTIVE_HANDOFF.md。

最新OBS输入热修已部署：宿主消息先投递再消费，双窗口链顺序及连续点击组合回归通过；默认左上，旧位置保留并有复位按钮。备份obs-recorder-20261108-103639，51份SHA一致、2140份用户数据保持。实际游戏待验收，权威入口docs/OBS_ACTIVE_HANDOFF.md。

当前最新状态与入口：用户已确认游戏关闭并要求部署，OBS交互/自动保存/游戏结果命名版现已部署，51份SHA一致、2139份用户数据保持，新助手v4管道确认通过。备份obs-recorder-20261108-102142。下一步游戏内验收，以docs/OBS_ACTIVE_HANDOFF.md为准；此前先不部署的约束已撤销。

## 当前实施：OBS独立录制与成绩筛选

用户已授权继续，权威检查点为[完整实施计划](OBS_RESULT_FILTER_IMPLEMENTATION.md)。P1/P2草稿已开始，P3独立DLL/桥接和P4验证部署未完成；严格按两个勾选＋条件下拉的中文界面执行。不要退回仅监听调查，也不要把尚未验证的草稿部署为完成。

## 2026-11-07最新：OBS自然FAIL→成绩→退出/重播监听

用户准备在新对话执行实际实验，权威执行入口为[OBS命令监听交接](OBS_COMMAND_LISTENER_HANDOFF.md)。工具链已核对，不再以REA provider未配置为阻碍；按自然FAIL、成绩Enter、菜单重试/退出做单会话Frida、AHK与截图采集。当前仅交接完成，监听入口未定位，不改正式OBS或歌词。下方逐字歌词任务保留为此前工作记录。

## 2026-11-04最新：数字内部唱法

本批已部署并独立核验：5文件、309首B一致，4481其它文件保持、ZIP通过。DLL19612BA84CFB071287F70E523175066D510A820A811CF62BA9775BF08352A8C2；备份timing-patterns-20261104-023840，凭据artifacts/b-numbers-20261104/deployment-independent-verification.json。固定覆盖为已部署；下一步用户实机听验。

先读AUDIO_NUMBER_TIMING.md。artifacts/b-numbers-20261104为本轮，GPU批次已结束；完整CTC概率避免短读法的平均分偏差，PV057六行通过31/31。旧9146保持，新9152原始/8902实际/250容量；固定覆盖已重生。309首生产、两分辨率几何、541帧带声视频解码、DLL装载通过，声音未验收。安装状态见本批deployment/独立凭据。没有数字可见Ruby；数字组计时，未宣称逐个数字有发音边界。其它缺源/不稳定数字行保留回退。

## 2026-11-02最新：未匹配全库补扫

用户随后确认退出并要求部署，现已部署：200份文件独立SHA通过，全部309首安装B旁路与本轮候选一致，4285份其它文件保持，ZIP完整性通过。备份artifacts/deployment-backups/timing-patterns-20261102-231740；凭据artifacts/b-unmatched-20261101/deployment-independent-verification.json。固定覆盖表已部署；声音/自然感待用户验收。

先读B_UNMATCHED_REPAIR.md。artifacts/b-unmatched-20261101四批GPU已结束，无运行锁；新增586行/196首，原8560行保持，候选309/9146生产通过，实际8896字/词、250容量。Packaged22/22、PV61223/23、Dear保持；602帧连续回放通过，声音未听验。固定覆盖表已从本轮真实几何重生；246首未全覆盖完整清单candidate-report/unmatched-pvs.md。统一DLL保留字体快捷键改动已构建，安装状态以本批deployment.json及独立核验为准。剩余875不稳定、666读音等原因分列；不重复启动旧整曲批、不启用主动7行回退。服装预览跳歌误发已取消，不处理DivaInGameSearch。

## 2026-10-29：重复首轮与逐句声道证据

入口 docs/REPEATED_AUDIO_OCCURRENCES.md。全库389行弱证据风险、58行另一声道实验；PV726第13/14行确认另一组原轨含两轮固定歌声，独立首词锚排除前置感叹声，采用第一轮，未实现循环显示；上行尾元音约771ms不确定性保留，不宣称精度通过。PV244采用24行更强且稳定的完整词上下文，「だい」60→420ms；短促音快扫仍未全消除。PV055四行及PV049三行无可靠首轮证据，按用户要求回退整句渐变。候选309/8560生产加载通过，实际逐字8309/容量回退251；Dear与其它304首时间文件保持，1533帧视频完整解码/像素检查通过，听感未验收。本轮已部署且独立核验，详见下方补记。

部署补记：已确认游戏退出，完成7份文件备份/安装及独立SHA；309份安装B旁路与本轮缓存一致，4477份其它文件保持。DLL SHA-256 07508D7BD0A15F801A17DB1641A1E72E0AC21406C76EB1DFDD6A7AAD3562D1BC；备份 `D:\Work\Projects\VibeCoding\DivaKaraOkeLyrics\artifacts\deployment-backups\timing-patterns-20261029-001337`。覆盖表已重生为已部署状态，声音/自然感待实际验收。

## 2026-10-28：全库典型异常追查与候选

入口 docs/TIMING_PATTERN_REPAIR.md。309首/11151行扫描完成，风险不等于错误。修复音频/PV时钟（真实MUSIC_PLAY非零10首），GPU重新计算；PV438稳定整曲证据自动选择22行。句内标点突跳及换行压缩长音新增通用保护，容量不足恢复旧规则。候选309/8567通过生产加载，8314实际逐字/253旧容量回退保持；Dear32张RGBA逐字节保持。PV091单帧最大93.60→9.56px；PV091/PV438共842帧解码、单调检查通过，未人工听验。固定覆盖表已从本轮候选重生并备份旧表；本轮候选现已部署并独立核验，详见下方部署补记。PV049多轮重复结构、PV612来源EARPHONE不完整消费及其它短路径尚待解决，不宣称所有问题消除。

部署补记：用户确认退出后已完成13份文件备份、直接安装与独立SHA核验；309首安装B时间文件与候选一致，4471份其它文件保持。DLL SHA-256 5319AEE89814DA08C16113A638416BF41DA277064C20A1C7852164CF9CC14004。备份 `D:\Work\Projects\VibeCoding\DivaKaraOkeLyrics\artifacts\deployment-backups\timing-patterns-20261028-015937`；凭据 `artifacts/timing-patterns-20261028/deployment-independent-verification.json`。固定覆盖表已同步为已部署状态，声音/自然感仍待用户验收。

## 最新入口：自有A/B局部视觉后处理（2026-10-28）

用户要求执行VISUAL_WIPE_POSTPROCESS_PLAN并全局应用，明确脱离MiliKara继续自有A/B。视觉层在既有displayTiming之后建立局部共享虚拟时钟，MiliKara全部跳过；A26/B74处通过，新增偏移≤25.466ms，原始和已有显示时间不写回。十二组1080p/4K60旧/P1/P2及两组横向合唱工程验证通过，保护片段保持，声音仍需实机验收。用户授权代关游戏，已正常关闭DIVA47484；部署凭据artifacts/visual-wipe-20261027/deployment.json及独立核验。默认局部开关开启，关闭回当前基线，A/B选择及用户配置其它字段保持。先读VISUAL_WIPE_POSTPROCESS.md。


部署补记：5份文件备份/直接部署及独立SHA/ZIP检查通过；冻结的SRT/TSV共2426份保持，歌词、字体及其它配置保留。DLL SHA-256 8035A6C6C70ADAF4A73D6C3A69A438FEAAA90575D4E61492A83F2467C3C770B8；备份 D:\Work\Projects\VibeCoding\DivaKaraOkeLyrics\artifacts\deployment-backups\visual-wipe-20261028-003858。新增局部开关已开启，现有A/B选择保持；无MiliKara依赖。声音/自然感仍待实机验收。

## 最新用户要求：现有扫光的局部后处理计划（2026-10-27）

用户对比后认可当前带后处理方案，要求制定可实施计划；入口 VISUAL_WIPE_POSTPROCESS_PLAN.md。先保住现状，只自动修整局部弱边界及速度突变，正常片段不动。首交付P0/P1小样本带声对照，验证后再加局部曲线和平滑推广。原声学/人工记录、歌手合唱及旧显示回退保留，不重做MiliKara接入。本轮仅保存计划，未改代码、时间数据或部署；不能把研究参数当已验证效果。

## MiliKara首批四首已接通并部署（2026-10-27最新）

先读MILIKARA_RUNBOOK.md。原版cf4c55b零源码修改，本机8766工作台正在运行；入口tools/run_milikara.cmd、tools/sync_milikara.cmd。Dear/PV809/PV261/PV249自动对齐、网页修改锁定局部重跑/采用、完整回收与v5生产加载、统一构建部署已实跑，119/152可表示且逐字显示；精度0行确认。原A2533/B8567和现场配置保持，默认未强切新路线。DLL11690FE8F0F15617D3A1FAD072A0C92A355512084DF873CA8082A651DD560F48，备份milikara-20261027-230916；凭据artifacts/milikara/deployment*.json。固定覆盖表三路线分别列出，不能相加。

下一步用户听验/实机切换，禁止把部署或网页播放推进当声音精度通过。PV261是混合原轨；PV249大量英语/不完整读音保留待处理。上游可选分离组件未安装，结构性修改自动重建未实现；现有项目和人工历史不可覆盖。下方“尚未安装/启动”的文字为此前计划交接历史，不代表当前状态。

## 当前用户指定：MiliKara 完整工作台接入（2026-10-27）

先读 MILIKARA_INTEGRATION_PLAN.md。用户明确要“直接接入原版 MiliKara + 中间适配层”，包含完整网页、波形、原曲/人声/伴奏、人工预览编辑/锁定/局部重跑，默认仍全自动；已要求写计划后新建对话开始执行，不再受此前只读调研限制。优先公开 HTTP API、prepared/alignment/project 格式，首阶段 Dear 原版网页真实贯通，之后来源保真回写游戏。计划已核查上游提交 cf4c55b35d24edf925f85152508a11a3e49cd49c；当前尚未安装/启动/桥接或部署，不能声称接入完成。不要用简化自制前端替代需求，不先全库跑，不把人工或held推定标成audio_ctc。下方为已部署基线与历史交接。

## 最新入口：全库显示顺序及短字约束（2026-10-26）

用户要求全局离线检测，并在睡前授权继续自行验证。B原时间不改，加载后character_display_timing.h生成独立顺序/速度副本；5857处原交叠显示归零，8314行保留逐字，253行容量不足连续整句，报告分列。PV26119处交叠清除仍38行；Dear24行时刻和16张旧生产回放像素保持。C++60Hz及边界±1ms全行曲线、原始/显示逐段TSV、连续DX11 PNG/MP4及像素检查都可离线复跑；声音未验收。部署凭据artifacts/audio-plan-b-display-20261026/game-preview/deployment.json及独立核验。详情AUDIO_CHARACTER_DISPLAY.md。


连续动画补充：PV261全部反馈区间生成8段60Hz真实生产回放，共644帧，均完整解码；按生产行身份/透明度识别28次正常淡出，未解释的同一行像素倒退为0。正文和每组Ruby均完成全行60Hz与边界±1ms曲线检查。Dear16份原回放像素一致；声音/自然感仍需人工验收。


本轮部署完成：316份文件及ZIP独立SHA/CRC核验通过，原309份A和309份B声学旁路保持。DLL SHA-256 2185DB520D480951FA49133E5280CE092E7F8040B9EE34FDE0FC6A358F263C53；备份 D:\Work\Projects\VibeCoding\DivaKaraOkeLyrics\artifacts\deployment-backups\audio-plan-b-20261026-022103。实际逐字显示8314行，253行容量降级；声音/自然感仍待用户验收。

## 最新入口：十首补扫与六图修复（2026-10-26）

本轮B8567行生产可加载候选、原始8711行；A2533保持。Dear整曲24行连续对齐，PV809整曲失败路径拒绝，短元音/促音显式合组，B尾标点随末音。十首混合/分离双路线均真实跑完，仅PV255用估计人声，其余9首混合直配。用户已退出；统一部署凭据artifacts/audio-plan-b-feedback-20261026/game-preview/deployment.json，独立核验后为部署完成。声音和新增实机仍未验收；执行过程及复现AUDIO_PLAN_B_FEEDBACK_20261026.md。


部署补记：本轮已完成备份、直接部署及独立SHA/ZIP核验；314份部署文件、309份A文件保持。DLL SHA-256 BBE174862B55429AB6445EB2EAAC5F0FE77DE9CC2C618BDFA170F52B79242DC6。备份 D:\Work\Projects\VibeCoding\DivaKaraOkeLyrics\artifacts\deployment-backups\audio-plan-b-20261026-011855。游戏内声音与新增效果仍待用户验收。

## 全库方案B游戏试验版已部署（2026-10-25）

309首GPU批跑结束，11151行中8414行原始候选、107133个假名单元；独立校验后8275行可表示为完整正文/Ruby并通过生产C++，Dear24/24。方案B覆盖固定入口artifacts/audio-plan-b/coverage.md/json/csv，分原始候选/游戏试验/精度验收；正式声学精度验收仍0，不能与A口型2533行相加。PV261等没有既有非空人声分轨的曲整句回退，未擅自增加分离模型。

已新增独立v4 audio_ctc协议与同曲即时A/B开关。Ctrl+G→Lyric→「方案B：音频对齐（取消回到A口型）」；已默认开启供用户直接验收，取消立即加载原A，无需重播/换文件/再部署。B文件是lyrics/PVnnn.timing.audio.tsv，A .timing.tsv的309份哈希全部保持。B缺失或非法清空计时并整句回退，不暗混A；SRT、Ruby、歌手、时钟和布局保持。v4只接受audio_ctc，缓冲≤1000ms是存储/搜索边界，实际候选来自±500ms片段，非误差保证。

A2533/B8275全库生产加载、62首歌手/生命周期、A22→B24→A22即时切换、旧协议/混合标签/超界原子拒绝通过。统一Release/x64与独立DLL装载通过；Dear1080p/4K生产DX11回放、B面板24/24和第5/23句PNG已实际读取。声音和实际游戏效果待用户验收，未用computer use或改Hook。

游戏退出后已备份直接部署DLL/PDB及309份B旁路，仅新增/开启audioCharacterTimingEnabled。原A文件和其它TOML设置独立比对保持，ZIP CRC通过。DLL SHA-256 E4918E258A2F81187EDC5025DA5A9033912811E36E0A1242833C1CF137F2B073。备份D:\Work\Projects\VibeCoding\DivaKaraOkeLyrics\artifacts\deployment-backups\audio-plan-b-20261025-235315。凭据artifacts/audio-plan-b/game-preview/deployment.json及deployment-independent-verification.json；8275是游戏试验候选，不是精准已确认行。

23-b一次性自动化已执行并删除；GPU批次已结束，不再后台占用GPU。原始批入口此前LF问题已修为CRLF，后续可双击tools/run_audio_plan_b.cmd，直接Python批算不调用GPT。下一步收集实机A/B反馈和上下文稳定性，不扩大自动发布。

## 23点方案B GPU批跑续研（2026-10-25）

23:00一次性续研已执行。发现此前cmd入口因LF换行被Windows错误解析，实际全库没有启动；已修正CRLF并真实完成Dear24/24行GPU候选，再启动可见全库批处理。当前进度快照302/309首、8224行原始候选，实际进程见artifacts/audio-plan-b/run.lock；读取日志/锁确认结束前不要重复启动或修改已绑定算法。最终统计以独立B覆盖表为准，不以本段快照当完成量。

方案B固定独立入口artifacts/audio-plan-b/coverage.md/json/csv；与A口型2533行分开，正式音频仍0行。Dear24行均有模型原始候选，其中16行留边变化超过100ms；这不是已测听感误差。MP4对照样本已生成artifacts/audio-plan-b/previews/Dear-B-row01.mp4、row05、row23，原500ms/缩短250ms两组同时呈现；PNG及编码后解码PNG已实际读取，中文缺字已修复，声音/准确率等用户判断。HTML也已生成，但离屏浏览器未得到截图，不冒充浏览器验收。

GPU实测11次总推理0.575秒、约1393MiB张量峰值，CPU/GPU最大token差约20ms；源仓库和模型未修改。批处理不调用GPT。简单命令tools\run_audio_plan_b.cmd --all；说明docs/AUDIO_PLAN_B_RUNBOOK.md。剩余工作：全批次结束后运行summarize_audio_plan_b.py独立补全结构回退曲分母并核对音节；用户听验后再研究边界上下文和正式协议，暂不覆盖游戏。

## 人声声学对齐首次模型实验完成（2026-10-25）

音频计划A0/A1已经真实执行，计划AUDIO_CHARACTER_TIMING_PLAN.md；CPU四线程、固定Yohane和日语模型，11次人声/缩短留边/伴奏/静音/错词推理，原token与41个假名候选已保存且完全离线复跑。首句留边变化最大约30ms，第5/23行约510/751ms，后两句不可靠，不能当新增可用。分数高低不是正确概率，声学真实误差仍未测；正式音频0行、口型2533行不变。分析artifacts/audio-character-timing/analysis/report.md。GPU未使用，无需切换性能模式；小段5–8秒约0.9–1.5秒推理，仅此测速口径。下一步A2查漂移与上下文、建立独立听验参考，未校准前不部署。

## 音频逐字路线已开始执行（2026-10-25）

用户已要求制定并开始音频逐字路线，权威执行计划为[AUDIO_CHARACTER_TIMING_PLAN.md](AUDIO_CHARACTER_TIMING_PLAN.md)。已冻结Dear三句输入和Yohane提交9b662fc02732243631d2229c43a800bd1eb5a329；隔离CPU环境核心依赖已安装，先跑人声/伴奏/静音/错词及留边稳定性，不要求用户切换GPU性能模式。首个模型实验启动中，结果以artifacts/audio-character-timing/为准；正式2533行保持，声学精度尚未验证。

## 第三轮口型迭代与最终注音合流已部署（2026-10-25）

从注音任务最终验证快照artifacts/furigana-repair-20261025/final-verified/export/cache接入，重新学习并生成309首。225首至少一行、2533/11151行可用，较2147新增386；原2147逐项无回退/变时/粒度变化。新增386保留全部原假名与正常音节，332行含词组跨度，54行为字/假名簇跨度，不伪称全部严格逐字。固定86首中低覆盖范围973→1138行，65首新增，26首达到至少50%。

PV0287→12/21、PV1002815→17/21、PV6158→11/32、PV2490→1/45、PV0410→6/30、PV26117→19/38；PV73015→19/37、PV81014→18/30，Dear22/24保持。PV041前两句恢复；PV615截图第4句、PV261第3句、PV249英语Sunday/Monday仍未解决。新机制有亚毫秒取整、条件本曲编号、隔离片段、同元音共用组、上下文桥接、三句窗口、长E候选、归零边界、双分支同输出，以及五句两折复核的A/E有限复用。只对回退行重试，不改原首选或游戏Hook。

Python真实/正反例及有限类别独立640例、309份/2533行生产加载与62首歌手/生命周期、统一Release与独立DLL装载通过。五首1080p/4K生产DX11离屏完成并实际读PNG；PV249停顿像素一致且后续推进。新注音partial/reading_only_anchors/reference_spans不进入整行演唱推断；模型自动识别读音/源码变化并重学，生成过程中依赖变化阻止混版清单。

游戏退出后备份并直接部署1731运行文件及配套工具；保持新注音、五份配置、字体/声部/音频/OBS。备份D:\Work\Projects\VibeCoding\DivaKaraOkeLyrics\artifacts\deployment-backups\v3-library-20261025-211728，DLL SHA-256 `B17C6A4AE6D6598AC1B8921A2E3EAFA13386CCB8391E3706431A3DE106FDE7AF`。固定覆盖表与JSON/CSV同步本轮，旧2147报告留history。详见CHARACTER_TIMING_ITERATION_3.md与artifacts/v3-iteration-3/validation.json、comparison.json、deployment.json。BUILD / LOGIC / PRODUCTION LOADER / OFFSCREEN / DEPLOYMENT VERIFIED；新增游戏声音/画面IN-GAME VERIFICATION REQUIRED，声学误差未测。

## 并行注音修复已部署，可直接作为新输入（2026-10-25）

最新注音缓存为`artifacts/furigana-repair-20261025/final-verified/export/cache`，游戏成功缓存同步；768行获补，原765个整句无注音行消除，PV403第19行仍有局部余缺。原2147逐字行保持，只重绑Ruby文件哈希，未增加口型时间。DLL保持8AB38B083237017BC0C1AF086269321964E5DC72DE7D6D7724F60D6D746E179C。已部署1731份数据与8脚本，固定覆盖表同步且保留旧表历史。

继续逐字研发时读取本轮HANDOFF.md；新审计status=partial的anchors可以作局部证据，reading_only_anchors有位置歧义，8行reference_spans是阅读参考而非演唱确认，不能作为口型/声学真值。当前时间覆盖仍214首至少一行/2147行，不应误认为补注音就自动支持逐字。下方时间算法交接保持，仅更新输入来源。

## 最新入口：第二轮已部署，远未普遍可用（2026-10-25）

用户要求持续优先“口型很多、数量近读音而整首零覆盖”的PV，不能Dear特调。第二轮已通用修复并全309首重算：214首至少一行，2147/11151行可用（19.3%）；PV065《ハジメテノオト》原版28/28行有时间数据，不等于声音精度通过。旧960行逐项不回退不变时；Dear22/24保持。PV73015/37、PV81014/30；原零覆盖PV03012/32、PV2278/27、PV2216/48、PV09414/32。支持包含词组/显示行尾代理，不等于声学精确。

关键新证据是PV227首口型先于LYRIC约47ms，硬分桶导致每句少本句开头、多下一句开头。现在两句完整序列唯一首/中/尾切分，v3显式mouth_lead_proxy保留一条持续首音的提前起点，SRT显示/歌手保持，1000ms仅格式/搜索边界。未统一偏移，未删普通音节。其他修复：同读音证据去重、原事件优先/参数更新备选、短暂桥接、多轨完整验证、16个跨曲编号和9首局部三句编号复核、固定假名外来语补证。详见CHARACTER_TIMING_ITERATION_2.md和协议文档。

Python正反例、309份/2147行生产加载、62首歌手/生命周期、v3非法文件拒绝、DX11及四首1080p/4K离屏通过；停顿像素和提前首字PNG实际检查。已统一构建、独立装载、备份并直接部署，1731运行文件/依赖/配置SHA及包CRC独立复核通过。DLL `8AB38B083237017BC0C1AF086269321964E5DC72DE7D6D7724F60D6D746E179C`；备份artifacts/deployment-backups/v3-library-20261025-104111；本轮凭据artifacts/v3-iteration-2。保留用户设置与原SRT/Ruby/声部，未动hooks/偏移，未用computer use；06-00自动化此前已删，不重建。

下一步读comparison.json低覆盖优先复核：PV420、419、643、422、721、249、41、414，已按单轨数量近普通元音而非总口型膨胀排序。继续查完整编号族、读音/实际唱法、更长连续段；英语链、其他动画路径与声学误差仍未完成。PV253原LOL0/43、X版PV8118/43及erase or zero10/62仍为未验证实际演唱/音频身份的条件候选，不能据此推翻用户剧情/无关口型反例。新增游戏听感与整体效果仍IN-GAME VERIFICATION REQUIRED；不再computer use。下方入口均为历史。

## 最新入口：全库验收版已部署，等待用户实测（2026-10-25）

用户要求直接全体部署，已完成309份生产加载/960行状态、既有62首歌手与生命周期、DX11及1080p/4K生产回放；新恢复行与轨道提示图已读取。DLL/PDB统一构建、装载及备份部署，1731份运行文件与工具/DLL独立SHA复核、包CRC通过。DLL `6162FC6EF7A67DF9824BFC478019A41C978529160E4C574072A78A9206E71C73`；记录artifacts/v3-library/deployment.json、validation.json，备份artifacts/deployment-backups/v3-library-20261025-060421。已开启characterTimingEnabled，其他设置保持。

309首均安装旁路，131首/960行有可用数据；PV04522/24行（含词组和显示行尾代理），第5/23句仍回退。新增上下轨句号/推进方式提示，用户可直接启动游戏测试。使用CHARACTER_TIMING_LIBRARY.md，逐曲名单artifacts/v3-library/coverage.md；LOL两版本全部回退、erase or zero仅第4句代理，不能把候选当音频真实性证明。真实声学误差和新增实机效果未验收。

06:00任务已执行完成，自动化06-00已删除。下一步按用户实际测试反馈推进，不继续computer use。下方06点交接及未部署描述保留为历史，已被本次部署替代。

## 最高优先入口：06:00离线续研（2026-10-25）

用户额度不足，已安排今天北京时间06:00在本线程一次性继续，自动化06-00 ACTIVE。先阅读[OVERNIGHT_CHARACTER_TIMING.md](OVERNIGHT_CHARACTER_TIMING.md)，其中完整记录未部署工作区、流水线、生产加载失败及下一步。当前安装版12/24行；新候选PV04522/24（含词组及显示行尾），全库131首/960行，尚未完成全库生产加载复测及新版DLL构建，不得当成部署成果。用户新增剧情/间歇/无关嘴型边界，重视LOL与Erase or Zero反例；尽量覆盖但不强配。用户已要求不用computer use，最后检查游戏已退出，部署前仍应复查。

## 最新实测：独立截图可用，PV045开头获用户确认（2026-10-25）

Computer Use更新后窗口截图仍超时；按用户授权改用独立Python环境mss，在正常用户会话成功捕获3840×2160桌面并用view_image读图，DIVA画面正常。sky无截图状态和输入API结合mss已实际打开面板并勾选实验逐字开关。用户随后自行完成播放测试，确认开头几句对齐通过，已停止后续电脑操作；不需再要求其重复测试这部分。

全部24行已自动处理，启用行1–3、6、13–18、20、22共12行，最晚约2:32；第7–12行连续回退，后面仍有成功行。下一最小研发任务为审查回退原因和可靠边界补证、C2实际误差测量，不能把用户开头确认扩大为全曲精度。持久配置仍为false：本次只在运行中打开开关，Ctrl+S保存步骤被用户中断，不擅自恢复电脑操作。截图入口scripts/capture_desktop.py，环境artifacts/visual-self-test/python，需正常用户会话；OBS备用本轮无需启动。后面的截图故障记录是历史首轮状态，详见最新STATUS.md与CHARACTER_TIMING_VALIDATION.md。

## 最新入口：第三版口型代理逐字实验（2026-10-25）

第二阶段已提交ee5066b并标记release-v2-singer-20261025，本地源码/安装Mod/DLL/PDB/依赖/资源归档全部校验通过。当前分支codex/v3-character-timing已实现PV045离线生成、严格哈希绑定加载、正文/Ruby独立变速填唱与manifest v4成套导出安装。12/24行发布mouth_proxy代理时间，其余回退；不是实际音频精度。默认开关关闭，旧配置保持。

最新DLL/PDB和配套数据已备份部署，SHA-256及1115份运行文件核对通过，详见STATUS.md、CHARACTER_TIMING_VALIDATION.md及artifacts/v3-character-timing/deployment.json。离线逻辑/生产渲染/1080p与4K通过；用户已授权computer-use自测，但@oai/sky仅能枚举窗口，截图在重新绑定后仍超时。遵循技能恢复上限，未启动游戏或使用盲目按键；没有实机通过结论。

下一最小任务：恢复可见桌面的截图通道后，实际PV045开关/暂停/重播/切歌验证；再实施C2真实音频边界和误差测量。C7其他来源未扩展。不得把1ms存储说成1ms准确，不能统一扣100ms或把基准姿态28当成真实静音。使用、合同和路线分别见CHARACTER_TIMING_USAGE.md、CHARACTER_TIMING_FORMAT.md、CHARACTER_TIMING_PLAN.md。

## 最新入口：单曲 PV 结束自动保存（2026-10-18）

已按现场 GameResultTask 修复自然结束不停止OBS，结束快照在原状态切换前异步发布，后台即时唤醒，人工暂停保留同一录制。生产管理器/Helper/歌词回归与DLL构建装载通过，4份文件已备份、直接部署并核对哈希，现有配置保持；详见STATUS.md及OBS_CONNECTOR.md。下一项为普通单曲在结束画面自动StopRecord、重播与尾帧的实际游戏验收；PV_END提前量预测仍未实现。

## 最新交付：自动扫描全量多歌手与独立人工修订

2026-10-15用户要求的工具集成已完成并直接部署。默认歌词导出自动扫描全部最终有效PV，不再写死六曲名单；309首中62首多身份候选生成、239首同身份跳过、8首角色资料不完整。完整输出与仅歌手补齐均验证，62首生产C++加载器通过；1113份运行时文件及工具缓存独立核对，安装目录真实CMD短入口成功。

人工文件与cache分开，位于游戏mods/MMFreeLyrics/artifacts/exported-lyrics/manual-singers/PVnnn.singers.manual.tsv，只改第四列auto/LEN/KAI/LEN,KAI/-。用户考虑自行标erase or zero，正式模板仍为auto，Agent没有填写人工声部。改后双击tools/apply_singer_marks.cmd重算并安装；严格时间/全文绑定，旧模板不覆盖，审计区分自动与人工。

文档docs/SINGER_EXPORT_WORKFLOW.md；工作区artifacts/singer-full-export/cache、manual-singers；部署/验证记录同目录deployment.json、validation.json。DLL仍FD686BCAD8CCACD3FF1C0F6B10A8241F799EAD50B4993BC8CA6F40DD67FE858E，保留三种颜色方案记录；本轮没有改渲染、口型阈值或逆向集成。LOGIC / DEPLOYMENT / CMD VERIFIED；声部真实准确率不因此宣称已验证。

## 最新交付：合唱上下双色可回退试用

2026-10-14 用户暂选上下双色，但认为视觉只是勉强、功能性好；保留三方案和图片供以后改方案二。方案二原位置有预热省略号，尚未实现。上下试用默认开启，Ctrl+G→Lyric→逐行歌手颜色可取消「上下双色」回到原横向渐变；方向存chorus_vertical，现有四色与阴影不变。

正文及注音按自身实际高度取色，20%窄过渡使用既有精细裁剪和UV插值；无新shader、Hook或口型规则变更。字体/UV/面积/索引/透明/配置回归、Release/x64和独立装载通过。游戏退出后15份文件已备份、直接部署并独立复核哈希。DLL FD686BCAD8CCACD3FF1C0F6B10A8241F799EAD50B4993BC8CA6F40DD67FE858E；记录artifacts/singer-mvp/vertical-deployment.json。三方案记录docs/CHORUS_COLOR_DESIGNS.md。BUILD / LOGIC / DEPLOYMENT VERIFIED；上下游戏视觉仍待验收。

## 最新交付：逐行歌手四色与合唱渐变MVP

用户已授权并完成实现、统一构建和本机直接部署，下一步由用户游戏内验收。现有歌词/字体/OBS保留。按Ctrl+G进入Lyric的“逐行歌手颜色”，第一、第二歌手完整四色及阴影默认展开，提供合唱渐变/融合纯色和即时预览。配置 singer-colors.toml，自动标记旁路 PVnnn.singers.tsv，支持按身份扩展及多人组合。

通用生成器 scripts/build_singer_timeline.py 与 tools/build_singer_colors.cmd 可复用，无需Agent，不解包。当前六首为PV041、062、728、802、611、268；用户确认愛Dee39–42正文初音/括号巡音，自动标记一致。用户确认erase or zero剧情MV存在无声口型，自动标签只能作推测；其29行保留默认。Catch the Wave六槽合并MIK，erase第三复制LEN槽不计新歌手。

BUILD/LOGIC/DEPLOYMENT VERIFIED；游戏内颜色/渐变/面板效果仍待验收。DLL SHA-256 01F2C9E562671C954B83BAA3E6178F0F402E2A9F341F69DC97192560A7554E21；备份 artifacts/deployment-backups/singer-mvp-20261014-003456；记录 artifacts/singer-mvp/deployment.json。完整说明 docs/SINGER_COLORS_MVP.md。本轮没有实现字级口型对齐、真实音频识别或新的内存逆向。



全量导出与部署完成（2026-10-10）：用户明确授权后，按当前有效9来源重新生成309首完整SRT/Ruby/审计，无新解包。927份安装文件哈希全通过；最新版界面修复DLL已替换游戏，哈希1377E54A2DB0D3A4AE091FE7146E2E9C13AF320CF78EB2B817AFF7B99FDE1DED；配套工具和Janome依赖已同步，现有配置/字体与OBS密码保持。旧322首经当前文件和原生成来源哈希重核后迁移所有权，回收13份当前未启用DLC来源的旧SRT；原DLL、全部歌词与注音、配置已备份。PV424注音与已验收文件一致。BUILD VERIFIED / LOGIC VERIFIED / DEPLOYMENT VERIFIED；新面板视觉与PV809注音、音频、真实录像仍由用户游戏验收。98行需读音复核，其中44行58字未确认，见审计。下方暂缓部署记录已由本次授权和部署替代。


振假名流程修复（2026-10-10）：确认游戏仅PV424有Ruby旁路，旧短入口遗漏批量注音。已将最终SRT行序→同源罗马音/Janome→Ruby TSV及审计→三件套哈希安装保护接通；修复长音符空值与送り仮名后缀拆分。309首SRT哈希不变，生成24313个标注；98行待复核，其中44行58字仍缺可靠读音，均有审计。不重新解包。PV809截图句注音已验证，游戏视觉仍需验收。界面右侧跟随布局/中文字形修复已构建并装载通过，DLL为1377E54A2DB0D3A4AE091FE7146E2E9C13AF320CF78EB2B817AFF7B99FDE1DED。用户要求不急部署先查注音，本轮新DLL及注音暂不写游戏，后续统一部署，不让用户自行替换。


最新部署（2026-10-10）：用户要求验收版必须直接应用到游戏，此约定已写入 AGENTS.md。主编排已备份并替换游戏 mods/MMFreeLyrics/MMFreeLyrics.dll，同时安装配套工具；部署哈希 E65A0746F285D1DEDD72732EDF51A7DF9381719A47B95F36C2838DC3549DF2D1 与统一构建一致（DEPLOYMENT VERIFIED）。部署时游戏已退出；下一步由用户启动游戏验收新面板、人声开关及 OBS。下方未部署描述属于此前打包阶段记录。


## 最新实施入口（2026-10-10）

用户确认歌词功能已验收完成，并授权三个 sub agent 并行实现新功能。以 PLAN.md“当前并行任务”为执行入口，最终游戏内 MVP 交给用户验收；不再要求重新验收歌词。

本轮禁止重复全量解包，复用已提取官方资料和 Mod 目录，规则见 EXTRACTED_ASSET_REUSE.md。历史资产副本本轮不清理。三路MVP已统一构建并通过独立装载，交付 artifacts/pv-tools-mvp/DivaPvTools-MVP.zip；下一步由用户按 PV_TOOLS_MVP_ACCEPTANCE.md 验收声音和真实录像，不重新卡歌词验收。


## 最新入口（2026-10-10）

用户已确认歌词导出工具、Non-Vocal 和 OBS 自动录制；本轮仅调查与计划，见 [PV_TOOLS_PLAN.md](PV_TOOLS_PLAN.md)。下一最小任务为 F1-A：复用已有总控整理短入口，工作区输出并校验，不部署游戏。

历史仅 PV424 的限制已被后续授权替代；不自写 CPK 提取器、运行时不解析资产、逆向变更须有证据等边界继续有效。DLL 装载已于 2026-09-28 恢复，见 STATUS.md“加载恢复验收”，本文末尾仍未加载的描述是旧记录。音频控制点和 OBS 本机录制仍未验证。


更新时间：2026-09-27。本文是下一次会话开始后的当前任务入口。

## 目标与卡点

最终产品目标是：在 KTV 渲染时能够在当前句开始前可靠预显示**下一句真实日文歌词**。现有显示 hook 只会在游戏已经显示本句时捕获当前文本，因此不能解决首次播放的下一句预告；必须先取得整首歌未来歌词的原生时间线。

已完成基础包 PV276 与用户实际测试的**官方 DLC PV424** 数据关联：

```text
原版 DSC：TIME + LYRIC ID 序列
原版 pv_db.txt：lyric ID → 日文文本
--------------------------------
结果：{ time, text }[]
```

这证明了资料可行性，但不是完整提取器、全曲处理或正式 KTV 开发。

## 已验证进度

- MMFreeLyrics 是 **RECONSTRUCTED BASELINE**；历史私有 `mos9527/srtparser` 不可访问，不能称为可复现的原始上游基线。
- 重建 DLL 已构建并人工游戏内验证可加载；硬编码双行 Overlay 与原生日文当前句均已有可见证据。
- 原版文本数据库已导出：`E:\SteamLibrary\steamapps\common\Hatsune Miku Project DIVA Mega Mix Plus\diva_main_region\rom_steam_region\rom\pv_db.txt`。这是 **EXTRACTION VERIFIED**；其中单一 PVID 的完整歌词表尚未核验。
- 当前 native display hook 仅提供已触发的当前句；其 4000 ms 估算ワイプ不是正式时间轴，也不能称为下一句预告已完成。
- PV276 的 `pv_276_normal.dsc` 已按 Open-PD-Script-Editor Future Tone 规则完整读取：64 个 `LYRIC` 事件（50 个非零文本 ID、14 个清屏 ID 0）与 `pv_276.lyric.001–050` 一一对应；时间单位为 10^-5 秒。详见 `docs/research/pv276-native-lyric-evidence.md`。
- PV424 不在基础 `pv_db.txt`，但存在于官方 DLC `diva_dlc00_region\rom_steam_region_dlc\rom\mdata_pv_db.txt`：完整歌词键为 `pv_424.lyric.NNN`，数据库同时声明 `rom/script/pv_424_{easy,normal,hard,extreme}.dsc`。已由既有 FarcPack 从 `diva_dlc00.cpk` 解出 Normal DSC；60 个歌词事件与 53 条官方文本对应，已生成并部署 PV424 原生派生时间线缓存。

## 强制顺序

1. 在游戏内播放 PV424，以首句、中段、尾句对照已部署缓存与 `currentPlaybackTime`。
2. 验收右栏在下一句开始前 3000 ms 出现、当前栏在 `end_ms` 退出，长空白区显示 `...`。
3. 三点同步通过后，再将运行时数据源由原生派生 SRT 缓存迁移为 `PV424.json`；不得扩展到其他 PVID、全曲扫描或新的 hook。
4. PV424 已由官方 DSC 与文本表生成 53 条正时长行（首句 1333–3770 ms、中段 85708–89270 ms、尾句 147770–157533 ms），并已部署原生派生 SRT 缓存。当前 DLL 使用左右等权交替轨：第 1 行左上、第 2 行右下、第 3 行左上；演唱行只在所属轨填充，另一轨显示下一句。下一步是在游戏内核对首句、中段、尾句与 `currentPlaybackTime`，并验收该切换。

## 明确边界

- 不自行实现 CPK 提取器，不猜测或逆向二进制 `pv_db`。
- 不把 X Song Pack、F2nd 或其明文 `mod_pv_db` 作为本 M0 的主验证来源；此前相关观察仅是历史探索。
- 原版 `diva_main_region.cpk` 的 `pv_db.txt` 是当前首选输入；DLC 的 `mdata_pv_db.txt` 在首个原版证明完成前不进入范围。
- 不实现通用数据库框架、全曲扫描、运行时新 hook、JSON 缓存或新的 KTV/SRT 行为。
- 现有 `LyricLine` 和渲染层不改动；外部 SRT 仅在原生资料缺失时后备。

## 验收

PV276 与 PV424 的数据关联均为 **LOGIC VERIFIED**。PV424 原生派生缓存与 DLL 已部署；时间和游戏播放时钟的三点同步、正式左/右双栏下一句预显示仍是 **IN-GAME VERIFICATION REQUIRED**，正式 JSON 运行时缓存加载尚未实现。

## 最新视觉交接（2026-09-27，下一会话第一优先级）

用户已在 PV424 游戏画面确认：词组 Ruby（平假名）显示正确，当前字体、描边和基本 KTV ワイプ可以作为已验证基线。当前已部署的 DLL 为 `artifacts/resolution-scale-build/MMFreeLyrics.dll`，SHA-256：`DA2D16DF69A7B2970ED050AFB4C8DC78E20F045CA5BCDA1249563F7D8B81B10B`。

该部署包含以下**尚待游戏内回归验收**的状态机修正：

- 普通相邻换句：下一句从前一句演唱期间持续显示到自己开始演唱，不能闪现、隐藏或替换为下下句。
- 长伴奏空档：空档早期仅显示逐秒圆点；距下一句开始最后 3000 ms 时，圆点保留且下一句稳定出现；不得先提前显示下一句、再隐藏、再显示。
- 水平位置：右轨由 `1 - 左侧安全边距` 镜像计算，不能单独保存成不对称值。

用户确认 `Y=0.72/0.88` 的上下距离过大，现已将游戏配置小幅回调为上轨 `Y=0.76`、下轨 `Y=0.88`（DEPLOYMENT VERIFIED）。仍须用含 Ruby 的真实 PV424 行截图确认不重叠且不过分分离。

### 4K / 分辨率缩放（已构建并部署，待游戏内验证）

现状：歌词使用固定 `fontSize=86` 物理像素；窗口从 1080p 改为 4K 时，歌词在画面中的相对尺寸会变小。用户要求歌词以 1080p 为视觉基准随输出窗口高度同比缩放：4K（2160p）应约为 2 倍视觉字号，且 Ruby、描边、阴影、圆点间距和两条轨道的避让距离必须同比缩放；ImGui 配置面板不需要随之放大。

实现已完成：歌词图集以窗口高度除以 1080 的倍率（限制在 0.75–2.00）于安全帧重建；4K 使用约 2 倍字形，Ruby、描边、阴影及圆点间距随倍率同比绘制，ImGui 配置面板保持原大小。为避免 172px 的完整日文范围造成 DX11 纹理断言，图集只构建当前 SRT/Ruby/已捕获歌词字符；没有歌词字符时仅保留基础字符集，待歌词进入后重建。该实现为 BUILD VERIFIED / DEPLOYMENT VERIFIED，尚需用户可见的 1080p/4K 对比验证；不要隐藏游戏窗口启动。

### 启动约定

此前测试使用的是 PowerShell `Start-Process -WindowStyle Hidden`，这是启动器行为，不是 DIVA 功能。用户明确要求：后续凡由助手启动游戏以测试，必须正常显示窗口，先说明测试目的，便于用户观察和纠正操作。
## 泛化启动更新（2026-09-27）

用户已确认 PV424 的游戏内效果。PV276 已生成并通过 JSON/SRT 一致性校验的 50 行基础包缓存（LOGIC VERIFIED）；后续覆盖以显式 PVID 的单曲离线任务推进，不做 CPK 全盘扫描或新的运行时 hook。PV276 的独立游戏内三点同步仍待后续验收。

## 全量缓存交接补充（2026-09-27）

此前“仅 PV424、不得批处理”的范围已被用户后续明确授权替代。当前可复用总控为 `scripts/build_installed_native_lyric_caches.py`，以 `artifacts/installed-native-lyric-sources.json` 作为本机官方资料包清单。本机游戏根目录只有四个官方 CPK；基础包产生 7 首、DLC00 产生 69 首，共 76 首原生派生缓存已通过 JSON/SRT 审计并部署。没有缓存时，KTV Overlay 保持关闭，游戏原版歌词始终渲染；这条运行时行为不变。

## 当前全曲库交接（2026-09-27）

此前 76 首仅是错误子目录的扫描结果，不代表曲库。当前官方与安装 Mod 的可复用入口是 `artifacts/installed-native-lyric-sources.json` + `scripts/build_installed_native_lyric_caches.py`。当前部署为 282 个逻辑 PVID 的正式 SRT；来源顺序是基础、DLC00、F2nd、X，覆盖项写入运行时 `native-cache-manifest.json`。F/F2nd Charts 的 `script_nc` 无 LYRIC，不应作为歌词时序源；F2nd 依 `mod_pv_db` 的逻辑 PVID→物理 DSC 映射生成。

## 最新加载恢复交接（2026-09-28）

优先级已从歌词效果验收切换为 DLL 装载恢复。已证实：其它 DLL Mod 和最小 MMFreeLyricsProbe.dll 可进入游戏进程；旧历史 config.toml 会被加载器跳过，现已以精简元数据保留 [freelyrics] 设置。正式 DLL 即使延后 DllMain 字符串路径与 Config 默认值初始化仍不能加载；最新测试产物 SHA-256 为 45FF931A649BC4CE18A7BB256204629E3CD06522704986E1541CD8380ADCA5E4。下一步应以最小增量隔离全局静态构造或链接依赖，恢复正式 DLL 进入进程后才做 PV424 或 PV276 的画面测试。所有测试游戏进程均需验证后立即退出。
