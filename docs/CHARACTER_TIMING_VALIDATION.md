# 第三版首轮实验验证记录

## 2026-10-25全曲库验收版已部署

309份真实时间旁路全部通过生产C++加载器及960行状态核对，先前PV021装饰/括号读音覆盖失败已修复并全库复测通过。Python严格13/含词组22、原12行保持、缺正常音节拒绝、重复歧义及安装保护通过；原62首歌手/生命周期、DX11透明与双色/长句、1080p/4K生产回放通过。新增第4句、后半段合组及45.84秒轨道提示PNG已实际读取，未以此冒充真实游戏同步验证。

DLL/PDB构建与独立加载通过，直接备份部署后1731份运行数据及DLL/工具SHA独立复核、ZIP CRC通过；仅开启characterTimingEnabled，其他配置字段保持。SHA-256 `6162FC6EF7A67DF9824BFC478019A41C978529160E4C574072A78A9206E71C73`。实际凭据artifacts/v3-library/deployment.json、validation.json、coverage.json；用户新增实机测试仍待反馈。此次未使用computer use。06点一次性自动化已执行并删除。

## 2026-10-25后续实测更新

用户更新应用后，Computer Use窗口截图实际测试一次仍超时。按用户提出的替代方案新建独立Python 3.12环境，安装mss/Pillow；隔离会话抓取失败，正常用户会话实际保存3840×2160 PNG，并通过view_image打开确认DIVA选曲画面正常。使用sky无截图窗口状态和输入API配合mss，实际完成Ctrl+G打开面板、滚动条上翻和勾选逐字开关；开关与提示在PNG中可见。持久配置为false，保存步骤被用户主动中断，没有继续操作。OBS备用无需启用，本轮未修改DLL或Computer Use内部程序。

随后用户自行播放PV045，明确确认前面几句对齐通过。记为PV045开头数句IN-GAME VERIFIED（用户确认），不扩大为全曲或量化发声误差通过。原始证据位于artifacts/visual-self-test/mss-normal-session、mod-panel、panel-pageup、timing-enabled；独立脚本scripts/capture_desktop.py支持间隔采集，当前记录的是桌面采集时刻，尚未建立游戏时钟采样关联。

实际启用第1–3、6、13–18、20、22行，共12/24行，覆盖最晚约2:32；第7–12行约0:53–1:20连续回退，不能理解成只处理了开头。未解行继续原整句渐变，后半段仍有自动成功行。

下方为本次更新之前的首轮验证记录，其“截图通道故障”仅指Computer Use自带截图，已由上述独立截图最小方案取得实际进展。

日期：2026-10-25。本次是PV045口型代理时间实验，第三版最终精确逐字功能尚未全部完成。

| 检查 | 结果与边界 |
| --- | --- |
| 第二阶段恢复点 | 提交ee5066b、标签release-v2-singer-20261025；bundle及四份ZIP逐文件哈希回读通过。 |
| 离线生成 | PV045全部24行自动处理，12行严格代理时间、12行回退；重复生成一致；默认不发布实验时间。 |
| 时间真实性 | 存储1ms，原始DSC为0.01ms；开始/结束实际误差未测。50/100ms是目标，非实测。 |
| C++生产加载 | 真实旁路12/24行、格式损坏/哈希不符回退、UTF-16代理对、分段分数、停顿、重播/连播通过。 |
| 导出安装 | v4清单、缺件拒绝、SRT/Ruby变动失效和用户修改保护通过；既有MVP/歌手导出回归通过。 |
| 绘制 | 生产DX11透明合成、上下双色、既有长句与字体回归通过；PV045真实正文/Ruby的1080p及4K离屏回放通过。 |
| 停顿 | 两分辨率18.85s和19.00s原始RGBA逐字节一致；16.60s与17.50s画面不同，确认推进。 |
| OBS | 既有协议/会话离线回归通过，本次未做真实录像。 |
| DLL | Release/x64与独立LoadLibrary通过，附匹配PDB；符号开启不取消Release优化。 |
| 部署 | 先检查无游戏进程；旧版备份后直接部署，1115份运行文件及DLL/工具核对哈希，5份用户配置保持。 |
| 实机UI | 已尝试computer-use，截图通道故障，未启动游戏，不记为通过。 |

构建DLL SHA-256：`2961E264C40850AC6DEAB9112CE1472AD7D16E14E4E061AC539192ADBAE8287E`。构建产物位于`artifacts/v3-character-timing/build`；部署凭据`artifacts/v3-character-timing/deployment.json`；旧版备份`artifacts/deployment-backups/v3-character-timing-20261025-015303`；补丁包`artifacts/v3-character-timing/DivaLyrics-V3-Experimental.zip`。第二阶段完整恢复包独立保留，不被本实验覆盖。

## Computer-use的实际尝试

已按computer-use技能读取guidance、confirmations及API，通过`@oai/sky`枚举桌面应用成功，选定现有DivaModManager唯一窗口。第一次截图报`FrameArrived timed out: timed out waiting on channel`；重新枚举窗口、重新取得该窗口后，第二次报`window capture timed out: timed out waiting on channel`。按技能的一次恢复上限停止，不使用旧坐标或盲目按键。未启动游戏、未修改锁屏/显示器/电源设置；没有证据表明超时来自锁屏、显示器关闭或某个特定程序。

本次因此不能检验真实游戏加载、面板开关、暂停重播、实时帧率及录像成片。也不能用离屏图替代嘴唇/实际歌声边界的同步测量。屏幕通道恢复后再继续这部分。

2026-10-25补充重试：用户将双显示器改成单显示器后，明确要求再次实际测试。重新枚举窗口、选定DivaModManager唯一窗口并激活，截图仍报`FrameArrived timed out: timed out waiting on channel`。随后重置node_repl会话，重新导入@oai/sky、枚举并绑定窗口，带截图与文本的状态请求再次报同样错误。两次均未返回截图，因此没有进行点击、按键或游戏启动。单显示器下仍可复现，不能据此认定双屏为根因；实机验收状态保持未完成。

## 可重复检查

在项目根目录运行：

```text
python scripts/verify_character_timing.py
tools\build_lyric_playlist_regression.cmd artifacts\v3-character-timing\export\cache
tools\build_ktv_render_regression.cmd
```

真实音频边界与误差、促音/拨音及重复尾音消歧、其他编号族/分支/多声部是后续工作，见[实施方案](CHARACTER_TIMING_PLAN.md)。
