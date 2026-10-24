# 第三版全曲库验收版

2026-10-25。309首均已生成可校验时间旁路，其中131首至少一行可用，共960/11151行；其余行使用原整句渐变。可用不等于整曲，也不等于已测得真实发声误差。逐曲名单见同目录CHARACTER_TIMING_COVERAGE.md；工作区凭据在artifacts/v3-library。

《Dear》PV045为22/24行，未解的是第5句和第23句。新增第4句「優しく微笑んでいるよ」保留可确定部分的字级时间，「微笑ん」合组；第24句的重复元音在「から」词组内保留歧义。既有用户确认的12行时间未改变。13行满足严格口型模型，其余恢复行包含词组与显示行尾代理，不把组内每个假名起止当成已恢复。

## 如何验收

部署时启用现有characterTimingEnabled字段；其余歌词、字体、位置、声部配色、音频和OBS设置保留。启动游戏播放已覆盖曲目即可。Ctrl+G→Lyric仍可关闭实验逐字，立即回到整句；面板新增上轨/下轨的实际句号和推进模式，不再只能看全曲可用总数。

优先检查PV045第4句、约0:53–1:20新恢复段、最后「から」长音；第5/23句仍是整句。再从逐曲名单选其他曲目，区分“这一行回退”与“整首关闭”。行尾提示“随显示”只代表填色在现有SRT窗口内结束，不能当作声学尾音已测量。

## 边界与验证

真正演唱、纯剧情不动嘴、间歇/无关口型分别保留证据。无事件、未知编号、多活动轨、读音未解与剧情无声不是同义词。当前PV253《LOL -lots of laugh-》及PV811 X Edition均0/43行；PV728《erase or zero》仅第4行有代理时间，其余61行回退。仅口型匹配不能证明音频身份或实际演唱，仍需真实听辨。

已通过309份真实生产C++加载与逐行状态核对、PV045严格13/含代理22及原12行保持、成套安装保护、既有歌手62首/歌词生命周期、DX11透明与双色、1080p及4K生产回放；新版UI预览已实际读取。Release/x64与独立装载检查后直接部署并核对哈希。游戏内新增行的听感、全部曲目效果及声学起止误差仍需验收；不宣称1ms存储等于1ms准确。

## 离线复现

安装目录tools/build_character_timing.cmd默认重建现有成功缓存中的全部PV并安装。数据来自既有源DSC/SRT/Ruby，不新解包、不改变行歌手。mouth-profiles.json保存自动编号候选与跨曲/本曲复核证据，实际生成仍要求逐行完整消费和合法范围。

以下命令在项目根目录的Git Bash运行：

```bash
python scripts/export_lyrics.py \
  --output-dir artifacts/v3-library/export \
  --rebuild-timing-only \
  --timing-all \
  --allow-mouth-proxy \
  --allow-group-proxy

python scripts/summarize_character_timing.py \
  --cache-dir artifacts/v3-library/export/cache \
  --output-dir artifacts/v3-library
```

全部309首加载验收命令为`tools\build_lyric_playlist_regression.cmd artifacts\v3-library\export\cache`。安装前会核对原文件所有权和哈希，用户修改继续受保护。
