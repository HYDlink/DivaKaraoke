# 第三版全曲库验收版

2026-10-25第二轮。309首均已生成可校验时间旁路，其中214首至少一行可用，共2147/11151行，PV065《ハジメテノオト》原版28/28行有时间数据；其余行使用原整句渐变。可用不等于整曲，也不等于已测得真实发声误差。逐曲名单见同目录CHARACTER_TIMING_COVERAGE.md；工作区凭据在artifacts/v3-iteration-2，通用算法与反例详见CHARACTER_TIMING_ITERATION_2.md。

《Dear》PV045为22/24行，未解的是第5句和第23句。新增第4句「優しく微笑んでいるよ」保留可确定部分的字级时间，「微笑ん」合组；第24句的重复元音在「から」词组内保留歧义。既有用户确认的12行时间未改变。13行满足严格口型模型，其余恢复行包含词组与显示行尾代理，不把组内每个假名起止当成已恢复。

## 如何验收

部署时启用现有characterTimingEnabled字段；其余歌词、字体、位置、声部配色、音频和OBS设置保留。启动游戏播放已覆盖曲目即可。Ctrl+G→Lyric仍可关闭实验逐字，立即回到整句；面板新增上轨/下轨的实际句号和推进模式，不再只能看全曲可用总数。

优先检查用户截图PV730第2句、PV810第3句；两首现在15/37和14/30行。原零覆盖PV030/PV227/PV221恢复12/32、8/27、6/48行，PV094恢复14/32。PV045第5/23句仍是整句，旧成功行均保持。面板“起唱先于换行”指v3保留早于SRT的持续首口型；“行尾随显示”只表示填色在SRT窗口结束，均不代表声学误差已测量。

## 边界与验证

真正演唱、纯剧情不动嘴、间歇/无关口型分别保留证据。无事件、未知编号、多活动轨、读音未解与剧情无声不是同义词。PV253《LOL -lots of laugh-》仍0/43行，PV811 X Edition为8/43候选；PV728《erase or zero》为10/62候选。新增候选仍未验证实际演唱/音频身份，不能据此推翻用户反例；需要真实听辨。

已通过309份真实生产C++加载/2147行状态核对、全部旧960行不回退不变时、PV045严格13/含代理22、成套安装保护、歌手62首/歌词生命周期、v3提前正文/Ruby与非法文件拒绝。PV730/PV810/PV094/PV227生产DX11在1080p及4K回放，停顿逐像素和提前首字已核对。Release/x64与独立装载检查后按约定部署核对哈希；具体以deployment.json为准。新增游戏听感、全部曲目画面及声学起止误差仍需验收。

## 离线复现

安装目录tools/build_character_timing.cmd默认重建现有成功缓存中的全部PV并安装。数据来自既有源DSC/SRT/Ruby，不新解包、不改变行歌手。mouth-profiles.json保存自动编号候选与跨曲/本曲复核证据，实际生成仍要求逐行完整消费和合法范围。

以下命令在项目根目录的Git Bash运行：

```bash
python scripts/export_lyrics.py \
  --output-dir artifacts/v3-iteration-2/export \
  --rebuild-timing-only \
  --timing-all \
  --allow-mouth-proxy \
  --allow-group-proxy

python scripts/summarize_character_timing.py \
  --cache-dir artifacts/v3-iteration-2/export/cache \
  --output-dir artifacts/v3-iteration-2
```

全部309首加载验收命令为`tools\build_lyric_playlist_regression.cmd artifacts\v3-iteration-2\export\cache`。安装前会核对原文件所有权和哈希，用户修改继续受保护。
