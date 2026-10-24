# 第三版逐字填唱实验

**最新全曲库验收版见[全库说明](CHARACTER_TIMING_LIBRARY.md)**：309首均生成旁路，131首/960行有可用数据；PV045从12行推进至22行，包含词组及显示行尾代理。部署启用开关，上下轨状态单独显示；下方12行描述属于首轮历史实验。

2026-10-25。第二阶段已冻结，见[第二阶段Release](RELEASE_V2.md)。第三版目前交付《Dear》PV045的口型代理时间实验，保留原行级歌词与歌手配色。

## 当前可以使用的部分

现有SRT、完整读音审计、源DSC自动生成`PV045.timing.tsv`和独立审计；全曲24行统一处理，12行满足首版严格条件，12行回退原整句渐变。新格式与[合同v1](CHARACTER_TIMING_FORMAT.md)一致，导出清单升级v4。

这12行使用动画命令触发到下一动画命令的代理时段，依据明确标为mouth_proxy。没有把基准姿态28认定为真实静音，也没有测得真实发声误差。其余行回退原因包括元音序列不一致、促音/拨音分界不明、动画终点越过行窗口；没有人工填写每字时间。

## 游戏内试用

1. 播放《Dear》PV045。
2. Ctrl+G打开Lyric面板，勾选「实验逐字填唱（口型时间）」。默认关闭，原设置保持。
3. 面板应显示当前曲目字级可用12/24行。先观察首句「あたま」对应「頭」分三段推进，之后的字按各自代理时段填色；上方假名独立变色。
4. 对照停顿、长音与实际歌声；未解行整句填唱。取消开关立即恢复原整句算法。

声部颜色继续按原行级歌手标签显示。切歌、重播、暂停与进度定位使用同一游戏时钟；不新增游戏Hook。此次安装不改用户字体、配色、音频或OBS配置。

本地离屏回放已验证1080p/4K，18.85s与19.00s代理停顿画面逐像素一致；演唱段画面有推进。该回放不包含游戏/OBS负载，不替代实机同步或帧率验收。

已构建并备份部署DLL/PDB及配套数据，1115份运行文件哈希核对通过。用户授权computer-use自测，但窗口枚举成功后截图连续两次超时，未能进行游戏操作；实机仍待验证，详见[验证记录](CHARACTER_TIMING_VALIDATION.md)。

## 离线重建

安装位置新增`tools/build_character_timing.cmd`，默认只重建PV045实验时间并安装，保留原SRT和歌手。使用现有成功缓存，无需重新解包；该入口依赖已有Python。

工作区单曲生成示例，以下多行写法适用于Git Bash：

```bash
python scripts/build_character_timeline.py \
  --cache artifacts/singer-full-export/cache/PV045.json \
  --output-dir artifacts/v3-character-timing/candidates \
  --allow-mouth-proxy
```

省略`--allow-mouth-proxy`时，候选仍写入审计，运行文件全部保留回退。要通过统一导出器重建已有成功缓存：

```bash
python scripts/export_lyrics.py \
  --output-dir artifacts/v3-character-timing/export \
  --rebuild-timing-only \
  --timing-pv-id 45 \
  --allow-mouth-proxy
```

首次需要先复制/生成完整的成功缓存到该output-dir/cache；目前工作区已准备好。参数支持显式选择，不在算法中维护逐句/曲目时间补丁。重建注音或歌手旁路时，已经启用的时间结果会按新依赖重算，不保留旧指纹文件。

回归入口：

```text
python scripts/verify_character_timing.py
tools\build_lyric_playlist_regression.cmd
```

## 仍待完成

实际开始/结束误差、音频补证、促音/拨音与尾音重复消歧、其他编号族及多人异词场景仍在后续阶段。50/100ms是研发目标，尚未达成。当前第三版是首轮实验贯通，不是整库精确逐字正式版。
