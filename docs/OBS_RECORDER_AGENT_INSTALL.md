# DivaObsRecorder：给 AI Agent 的安装与配置说明

本文件写给替玩家安装配置的 AI Agent（Claude Code、Codex 等）。玩家自己看的精简版是同目录的《安装与配置教程.md》。按顺序执行每一步：先运行“检查”，结果符合“期望”就进入下一步，否则按“处理”修复。所有命令都是 Windows PowerShell。

## 0. 红线（必须遵守）

- **不要修改系统设置**：防火墙、服务、注册表、计划任务、环境变量 PATH、电源与安全策略都不要动。需要安装软件（Python、ffmpeg）时，先告诉玩家要装什么、装到哪里，等玩家同意再装。
- **不要在远程或后台会话里启动录制助手**。如果你是通过 SSH、远程执行或服务账户在操作，你的进程在 Windows 会话 0，游戏在玩家的桌面会话里，二者无法通过命名管道互通。助手必须由玩家在桌面双击 `start_obs_helper.cmd` 启动。你可以停止旧的助手进程，但不要替玩家启动它。
- **不要打印、记录或上传 OBS WebSocket 密码**。只把它写进 `tools\obs-helper.json`，不要在对话、日志或命令输出里出现。
- **不要结束游戏或 OBS 进程**，除非玩家明确同意。替换 Mod 文件前，先确认游戏没有在运行。
- **OBS 的设置优先请玩家在 OBS 界面里改**。直接编辑 OBS 配置文件之前必须先关闭 OBS，否则 OBS 退出时会把你的修改覆盖掉。
- 保留玩家已有的配置：`mods\DivaObsRecorder\obs-tools.toml`、`obs-window.ini`、`tools\obs-helper.json`、`tools\obs-attempts.json` 升级时不要覆盖或删除。

## 1. 找到游戏目录

检查：

```powershell
$steam = (Get-ItemProperty "HKCU:\Software\Valve\Steam" -ErrorAction SilentlyContinue).SteamPath
$libs = @("$steam") + (Select-String -Path "$steam\steamapps\libraryfolders.vdf" -Pattern '"path"\s+"(.+)"' |
        ForEach-Object { $_.Matches[0].Groups[1].Value -replace '\\\\', '\' })
$libs | ForEach-Object { Join-Path $_ "steamapps\common\Hatsune Miku Project DIVA Mega Mix Plus" } |
    Where-Object { Test-Path (Join-Path $_ "DivaMegaMix.exe") }
```

期望：输出一个目录，下文记为 `$game`。处理：找不到时请玩家告诉你游戏安装位置（目录里应有 `DivaMegaMix.exe`）。

## 2. 确认 Mod 加载器（DivaModLoader）

检查：

```powershell
Test-Path "$game\dinput8.dll"; Test-Path "$game\config.toml"; Get-Content "$game\config.toml"
```

期望：两个文件都存在，`config.toml` 里有 `enabled = true` 和 `mods = "mods"`。处理：没有时请玩家先安装 DivaModLoader 或 Diva Mod Manager，本 Mod 依赖它加载。

## 3. 安装 Mod 文件

1. 确认游戏没在运行：`Get-Process DivaMegaMix -ErrorAction SilentlyContinue` 应无输出；有输出时请玩家先退出游戏。
2. 把 `DivaObsRecorder.zip` 解压到 `$game`，zip 内部已经带 `mods\DivaObsRecorder\` 目录结构：

```powershell
Expand-Archive -Path ".\DivaObsRecorder.zip" -DestinationPath $game -Force
```

   升级安装时，解压前先备份 `mods\DivaObsRecorder` 里的 `obs-tools.toml`、`obs-window.ini`、`tools\obs-helper.json`、`tools\obs-attempts.json`，解压后放回。安装包本身不含这些文件，正常不会被覆盖。
3. 检查加载列表：如果 `$game\config.toml` 里有非空的 `priority = [...]`，它就是加载白名单，必须把 `"DivaObsRecorder"` 加进去；装了卡拉OK（`"DivaKaraoke"`）时紧跟在它后面。用玩家的 Mod Manager 勾选启用也会自动写入。没有 `priority` 行时不用改。

期望：`Test-Path "$game\mods\DivaObsRecorder\DivaObsRecorder.dll"` 为 True，且（如有 priority）列表包含 `"DivaObsRecorder"`。

## 4. Python 3.8+

检查：

```powershell
python -c "import sys; print(sys.version)"; py -3 -c "import sys; print(sys.version)"
```

期望：其中一条输出 3.8 或更高的版本。处理：都没有时征得玩家同意后安装，例如 `winget install Python.Python.3.12`，或请玩家从 python.org 安装并勾选 “Add python.exe to PATH”。注意 Windows 自带的 “应用执行别名” 会让 `python` 打开微软商店而不是报错，以能真正打印版本号为准。

WebSocket 依赖已随包放在 `tools\obs_runtime`，**不需要 pip install**。

## 5. ffmpeg 与 ffprobe（可选，强烈推荐）

作用：玩家打歌中途按“重试”时，录像不中断，离开曲目后无损切成每局一个文件；“精确”模式还会用显卡精修新一局开头。没有时功能照常可用，自动按“直接重录”处理，每次重试新一局开头会少约 0.35 秒。玩家不想装 ffmpeg 时，可以把“重试切分”直接选成“直接重录”。

检查：

```powershell
ffmpeg -version | Select-Object -First 1; ffprobe -version | Select-Object -First 1
Test-Path "$game\mods\DivaObsRecorder\tools\ffmpeg.exe"
```

期望：ffmpeg 与 ffprobe 都能打印版本，或者 `tools\` 下放有 `ffmpeg.exe` 和 `ffprobe.exe`（助手优先使用这里的，其次是 PATH）。处理（二选一，先征得同意）：

- 安装到系统：`winget install Gyan.FFmpeg`（或玩家已有的包管理器，如 `scoop install ffmpeg`），装完需要重新打开终端。
- 不改 PATH：下载 ffmpeg 的 Windows 构建，只把 `ffmpeg.exe` 和 `ffprobe.exe` 复制到 `$game\mods\DivaObsRecorder\tools\`。

## 6. OBS Studio

### 6.1 版本与配置目录

```powershell
$obsExe = (Get-Process obs64 -ErrorAction SilentlyContinue | Select-Object -First 1).Path
if ($obsExe) { (Get-Item $obsExe).VersionInfo.ProductVersion }
```

期望：28 或更高（自带 WebSocket 5）。OBS 配置目录：安装版在 `$env:APPDATA\obs-studio`；便携版（例如 scoop 安装）在 OBS 程序目录下的 `config\obs-studio`。下文记为 `$obsCfg`。

### 6.2 WebSocket 服务器

检查（不要输出密码）：

```powershell
$ws = Get-Content "$obsCfg\plugin_config\obs-websocket\config.json" -Raw | ConvertFrom-Json
"enabled=$($ws.server_enabled) port=$($ws.server_port) auth=$($ws.auth_required)"
```

期望：`enabled=True`，记下端口（默认 4455）。处理：请玩家在 OBS 菜单 **工具 → WebSocket 服务器设置** 勾选“开启 WebSocket 服务器”，建议开启身份认证并设置密码。

### 6.3 录像设置（推荐值）

请玩家在 OBS **设置 → 输出**（输出模式选“高级”）确认：

| 项目 | 推荐 | 原因 |
| --- | --- | --- |
| 录像 → 录像路径 | 玩家想放录像的目录 | 所有成片与 `OBS弃片`、`OBS待检查` 子目录都在这里 |
| 录像 → 录像格式 | mkv | 断电或崩溃时不易损坏 |
| 录像 → 编码器设置 → 关键帧间隔 | 1 秒 | 重试切分只能在关键帧处无损切，间隔越短，新一局开头多带的上一局画面越少 |
| 设置 → 高级 → 自动重新封装为 MP4 | 关闭 | 开着会多一份 mp4 副本，助手不整理它 |

可选只读核对关键帧间隔（高级输出模式）：`Get-Content "$obsCfg\basic\profiles\<配置名>\recordEncoder.json"`，其中 `keyint_sec` 为 1 即可。

## 7. 写连接配置 `tools\obs-helper.json`

```powershell
$tools = "$game\mods\DivaObsRecorder\tools"
if (-not (Test-Path "$tools\obs-helper.json")) { Copy-Item "$tools\obs-helper.example.json" "$tools\obs-helper.json" }
```

然后把端口和密码写进去，格式：

```json
{ "host": "127.0.0.1", "port": 4455, "password": "OBS的服务器密码" }
```

- 密码来源：请玩家在 OBS 的 WebSocket 设置里点“显示连接信息”复制给你；或者在玩家同意后，从 `$obsCfg\plugin_config\obs-websocket\config.json` 的 `server_password` 读取并直接写入文件，过程中不要回显。
- `host` 只允许本机地址（127.0.0.1、localhost、::1），助手会拒绝其他地址。
- 用 UTF-8 保存，确认文件名不是 `obs-helper.json.txt`。

## 8. 启动与验证

1. 请玩家先打开 OBS，再在桌面双击 `$game\mods\DivaObsRecorder\tools\start_obs_helper.cmd`。黑色窗口应显示 “OBS Helper 已启动”，以及一行 “重试续录：已找到ffmpeg…” 或 “未找到ffmpeg…”。窗口需要一直开着。
2. 请玩家启动游戏，按 **Ctrl+G** 打开 “DIVA 自动录制” 面板，勾选 “启用 OBS 联动”，点 “测试 OBS 连接”，状态应显示 “OBS 已连接，认证成功”。
3. 如果你和玩家在同一个桌面会话里（不是 SSH），可以不进游戏，直接验证助手管道：

```powershell
$c = New-Object IO.Pipes.NamedPipeClientStream(".", "DivaKaraokeObsV1", [IO.Pipes.PipeDirection]::InOut)
$c.Connect(3000); $c.ReadMode = [IO.Pipes.PipeTransmissionMode]::Message
$b = [Text.Encoding]::ASCII.GetBytes("v1 99999 1 0 0 1 0"); $c.Write($b, 0, $b.Length)
$buf = New-Object byte[] 4096; $n = $c.Read($buf, 0, 4096); $c.Dispose()
[Text.Encoding]::UTF8.GetString($buf, 0, $n)   # 期望：Helper 就绪；等待游戏连接
```

这条消息的“开关”字段为 0，不会让 OBS 开始录制。

## 9. 推荐的面板设置（告诉玩家，由玩家选择）

- “游戏自动录制”：打歌时每局一个文件，按成绩自动分拣。
- “录像保留条件”：从宽到严为 全部保留 / 打完整首 / 通关 / FC / 零FINE。“通关” 以达成率是否到达该谱面通关线为准。
- “重试切分”：快速（默认，几秒完成，新一局开头带不到约 1 秒重试画面）、精确（离开曲目后用显卡精修开头，约 8 倍实时，打歌时自动暂停）或 直接重录（停录再开，不需要 ffmpeg，新一局开头少约 0.35 秒）。
- 录制只在开播那一刻决定；播放中途才开启联动或启动助手，这一首不录，从下一首生效。
- “不录制时在游戏内显示精修进度”：选歌界面左下角提示，录制时自动隐藏，不会进入录像。
- 精确模式的起点默认在重试那一刻前 0.2 秒。玩家觉得开头切得太紧或太松时，在 `tools\obs-helper.json` 里加 `"refine_lead_seconds": 0.3`（允许 0 到 1），重开助手生效，只影响之后的录像。

## 10. 排错

| 现象 | 检查与处理 |
| --- | --- |
| Ctrl+G 没有 “DIVA 自动录制” 面板 | DLL 没被加载：核对第 3 步的 priority 列表与 Mod Manager 勾选，重启游戏 |
| 面板显示 “录制助手未连接，请运行配套启动器” | 助手没开、窗口被关，或助手是在会话 0（SSH/后台）启动的：结束该进程，请玩家在桌面双击启动器 |
| 双击启动器提示管道被占用、游戏里又说没有助手 | 同上，有一个会话 0 的助手占着管道名：`Get-CimInstance Win32_Process -Filter "Name like 'python%'"` 查看 `SessionId`，结束会话 0 的那个 |
| “OBS 连接失败，请检查 OBS WebSocket 服务和 Helper 密码” | 核对第 6.2、7 步的端口与密码；OBS 是否已打开 |
| 黑窗口 “缺少 Helper 配置” 或 “请检查 JSON 文件格式” | 第 7 步文件不存在、文件名带 .txt，或 JSON 语法错误 |
| 黑窗口 “未找到 Python” | 第 4 步 |
| 黑窗口 “未找到ffmpeg，重试时停后立开” | 第 5 步；装好后重开助手 |
| 面板 “当前版本无法确认成绩” | 游戏版本与 Mod 适配版本不同，打歌录像全部进 `OBS待检查`，需要 Mod 更新 |
| 录像目录里有 “[录制中-xxxxxxxx]” 或 “[切分中]” 文件长期不变 | 查看 `tools\obs-recordings.log` 末尾与 `tools\obs-attempts.json` 中对应记录的 `reason` |

日志位置（都不含密码）：`mods\DivaObsRecorder\obs-runtime.log`（游戏侧状态）、`tools\obs-recordings.log`（每个录像的路径、切分与精修）、`tools\obs-attempts.json`（每局成绩与去向）。
