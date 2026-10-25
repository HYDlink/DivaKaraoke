# 方案B十首补扫与六图反馈

2026-10-26。309首原始候选8711行，8567行通过完整正文/Ruby及生产加载，比上一部署增加292。声学精度验收仍0行；A口型2533行独立。部署凭据artifacts/audio-plan-b-feedback-20261026/game-preview/deployment.json，不把生成当作部署。

十首通过既有审计定位：PV255、261、263、274、603、643、731、818、70210、70211。实际分别跑混合直配与官方HybridDemucs估计人声，两路各297个完整候选。分离不一定更好；仅PV255选估计人声，其余9首混合直配供听验。五行未通过游戏映射。PV261从0增加至38/38游戏候选，不代表准确率100%。两路原始token、负例、输入身份及分离权重哈希留在artifacts/audio-plan-b-mixed-20261026。未改第三方算法、原OGG或Hook。

Dear逐句裁剪抢到前后句发音。整曲完整24行连续消费后，第14句末音95530ms，第15句夜95750ms；第21句末148055ms，第22句首148175ms。第5句え约20→80ms，第11句促音っ20→260ms。没有统一平移或手工标时间。PV809整曲大幅错位，五行超缓冲，整曲路径拒绝并保留逐句路线，不能推广Dear经验为全库成功。

Dear第19句を和PV809第19句さえ的え仍只有一帧约20ms。一两帧、连续且同元音或同来源词的纯元音内部界改为显式显示合组；短促音与后音成簇，保留全部原音节和实际首尾。大间隔、长音、不同词不同元音不合并。不拉长短音、不按整行均分；显示合组代表内部边界未知，不代表单字精度恢复。

仅B的尾部纯标点随末发音几何跨度推进，不造标点音节、不延长到SRT行尾。省略号不能当作额外长音证据；A保持。

真实24行完整读音、原始记录哈希、相邻句顺序、事を/さえ合组及正反例通过；A309首2533行、B309首8567行、62首歌手生命周期及即时切换生产回归通过。统一Release及DLL独立装载通过。Dear/PV809的1080p/4K生产DX11回放完成，1080p对照PNG已实际读取。声音与新增实机效果仍需用户验收，不使用computer use。

Git Bash复现命令；勿为查看进度重复推理：

```bash
python scripts/verify_audio_plan_b_feedback.py

artifacts/audio-character-timing/gpu-venv/Scripts/python.exe scripts/run_audio_plan_b_mixed.py

artifacts/audio-character-timing/gpu-venv/Scripts/python.exe scripts/align_audio_plan_b_continuous.py \
  --pv-ids 45,809 \
  --output-dir artifacts/audio-plan-b-context-20261026

python scripts/export_audio_plan_b_preview.py \
  --audio-dir artifacts/audio-plan-b \
  --cache-dir artifacts/v3-iteration-3/export/cache \
  --output-dir artifacts/audio-plan-b-feedback-20261026/game-preview/cache

python scripts/summarize_audio_plan_b.py \
  --output-dir artifacts/audio-plan-b \
  --cache-dir artifacts/v3-iteration-3/export/cache \
  --preview-dir artifacts/audio-plan-b-feedback-20261026/game-preview
```


部署补记：本轮已完成备份、直接部署及独立SHA/ZIP核验；314份部署文件、309份A文件保持。DLL SHA-256 BBE174862B55429AB6445EB2EAAC5F0FE77DE9CC2C618BDFA170F52B79242DC6。备份 D:\Work\Projects\VibeCoding\DivaKaraOkeLyrics\artifacts\deployment-backups\audio-plan-b-20261026-011855。游戏内声音与新增效果仍待用户验收。
