# 字级时间旁路v1/v2/v3

## v5：原版MiliKara独立候选（2026-10-27）

META版本5，其余列数、UTF-16索引、SHA绑定、完整性及1000ms缓冲与v4一致；STEP/RUBY只接受milikara_ctc、milikara_manual、milikara_held、milikara_tail、milikara_mixed五种来源。生产结构逐条保存evidence，不将人工/长音后处理冒充audio_ctc。mixed代表合组跨度含不同来源，完整单元审计保留各自来源。v4不接受v5标签，v5也不接受audio_ctc或口型标签。

独立文件名.timing.milikara.tsv，由miliKaraCharacterTimingEnabled优先选择；关闭恢复原A/B，缺失/损坏/未解行回退。固定模型和decoder/4结果才可自动转换，未知外部导入需独立核查。完整alignment/project、模型原始时刻、人工覆盖与候选历史保存在桥接快照，TSV不承担完整项目备份。正文/Ruby分组变化拒绝盲写，时间分辨率不代表声学精度。

2026-10-25。对应生产读取器`Source/managers/character_timing.h`和编译器`scripts/character_timing_format.py`。读取器兼容v1/v2/v3。无提前首字的文件仍输出v2；需要提前首字时输出v3。v1只接受mouth_proxy；v2另接受display_end_proxy，代表末段按SRT显示窗口完成；v3再接受mouth_lead_proxy，保留先于换行的持续首口型。它们均不是声学精度测量。

## 基本合同

UTF-8无BOM、TAB分列、LF或CRLF行尾；所有时间均为歌曲绝对整数毫秒，使用半开区间。正文/Ruby下标为UTF-16码元，不允许落在代理项对中间。整数只允许十进制非负数，最大2147483647。文件上限8MiB，记录和跨度数量另有限制。

文本字段在分列后反转义：`\\`、`\t`、`\r`、`\n`；其他转义拒绝。文本不自动trim或改写。两个SHA-256为小写十六进制，绑定实际SRT与Ruby文件字节。

## 记录顺序与字段

每行先`LINE`，再按正文顺序写`SPAN`及其所有`STEP`，最后写该行所有`RUBY`。编号从1开始；范围下标从0开始。

```text
META    1或2或3  PVID  有效行数  ms  utf16  SRT_SHA256  RUBY_SHA256
LINE    行号  SRT开始  SRT结束  timed或fallback  完整正文
SPAN    行号  跨度ID  正文起点  正文长度  读音  character或group或cluster
STEP    行号  跨度ID  段号  开始  结束  起始分子  结束分子  分母  mouth_proxy
RUBY    行号  Ruby跨度序号  读音起点  读音长度  开始  结束  mouth_proxy
```

上方空格只是字段说明，实际文件必须用TAB。`META`恰好8列；`LINE`6列；`SPAN`7列；`STEP`10列；`RUBY`8列。每个有效SRT行必须有一个`LINE`，即使本行回退。有效行语义与现有加载器一致：正文非空且结束不早于开始；零时长行只允许回退。

## 校验与显示

- 全文、行起止、PVID、总行数、两份文件哈希全部匹配才接受。
- `timed`行正文所有发声字符必须覆盖；明确无声的空格和标点允许留空。正文SPAN不能重叠或倒序。
- 每个SPAN至少一个正时长STEP，进度从0完整单调到1；分母一致、整数分子衔接，段间可有空档。空档保持进度。
- 相邻正文跨度时间不能重叠。v1/v2起点必须在SRT行窗口内；v2可在末段以display_end_proxy按显示行尾完成，审计保留原动画终点。v3仅允许第一SPAN的第一STEP以mouth_lead_proxy先于行开始，提前不超过1000ms、时刻非负，且该STEP结束必须晚于行开始；禁止已结束的口型、普通未标记越界或后续段提前。1000ms是搜索/格式边界，不是发声误差保证。
- v3提前首字依旧使用原始歌曲绝对时钟求值，显示窗开始时可已部分填色；不截断起点、不从零重唱，不改LINE/SRT/歌手时间。若对应首个Ruby簇也提前，须有独立mouth_lead_proxy，正文也必须存在提前首段。提前过界、旧协议使用新标签或损坏整份文件均拒绝。
- Ruby逐个显示跨度完整覆盖，不能重复或漏假名，不允许跨代理项对切分。其几何和进度独立于正文。
- `fallback`行不允许携带部分启用的数据。损坏整份文件时整体回退，合法未解行只回退本行；SRT/Ruby和歌手身份保持。
- 加载先解析临时容器，校验全部成功才提交；加载失败不留下上首或部分字级数据。

正文一个字可有多个STEP。例如「頭」的三个发音可分别推进0/3→1/3、1/3→2/3、2/3→3/3。这个宽度分配是可视设计，不能称为汉字内部天然的发音位置。词组无法可靠拆字时标`group`，不能宣传为每个汉字起止均已确认。

审计JSON另存DSC原始整数、事件偏移、来源消费、歧义、编译原因、算法版本和实际误差字段。当前实际误差为null；旁路的1ms分辨率不等于音频误差1ms。

v2还记录非元音或重复元音的全部合法路径，将无法唯一切分的文字合为group；Ruby需有可确定的外部范围，否则该行仍回退。括号明示读音可与同读音底字合组，不重复消耗唱词。进度在组内是可视代理，不能冒充每字时间。跨PV编号候选保存在同目录mouth-profiles.json，输入哈希和采用的配置进入各曲审计。

## v4：独立音频CTC游戏试验

v4的记录列数与v3相同，META版本为4，STEP/RUBY仅接受audio_ctc，不接受任何mouth_proxy/display_end_proxy/mouth_lead_proxy混入。v1–v3不接受audio_ctc。源模型/token/声道/帧格点/裁剪及精度留在独立审计，不冒充口型或声学误差已通过。

SRT行窗保持；音频所有跨度允许在max(0,行起点−1000ms)到行终点+1000ms之内，仍严格正时长、单调、完整正文和Ruby覆盖，SRT/Ruby哈希相同；1000ms仅为文件搜索安全边界，当前来源实际±500ms。换行时按绝对时钟求已有进度，显示窗外的部分可能已完成或尚未显示，不平移声音或修改原SRT。文件名.timing.audio.tsv与A独立，面板可即时切换；非法或缺文件回退整句，原A完整保留。
