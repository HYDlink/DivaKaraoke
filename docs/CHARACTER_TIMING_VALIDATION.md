# 第三版首轮实验验证记录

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

## 可重复检查

在项目根目录运行：

```text
python scripts/verify_character_timing.py
tools\build_lyric_playlist_regression.cmd artifacts\v3-character-timing\export\cache
tools\build_ktv_render_regression.cmd
```

真实音频边界与误差、促音/拨音及重复尾音消歧、其他编号族/分支/多声部是后续工作，见[实施方案](CHARACTER_TIMING_PLAN.md)。
