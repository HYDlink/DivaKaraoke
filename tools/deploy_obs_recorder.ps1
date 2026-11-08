# 部署独立录制模块与只读桥接；先打包和备份，再替换，保留全部用户歌词/字体/配置。
[CmdletBinding()]
param(
    # 目标游戏目录：只在其mods/DivaKaraoke及mods/DivaObsRecorder内安装。
    [string]$GameDirectory = 'E:\SteamLibrary\steamapps\common\Hatsune Miku Project DIVA Mega Mix Plus',
    # 只生成公开安装包，不备份、不替换游戏目录文件；游戏运行中也可执行。
    [switch]$PackageOnly
)
$ErrorActionPreference = 'Stop'
try {
    $root = Split-Path -Parent $PSScriptRoot
    $artifact = Join-Path $root 'artifacts\obs-filter-delivery'
    $mods = Join-Path (Resolve-Path -LiteralPath $GameDirectory).Path 'mods'
    $old = Join-Path $mods 'DivaKaraoke'
    if (-not (Test-Path -LiteralPath $old)) { throw '缺少DivaKaraoke目录；旧名称安装请先运行rename_karaoke_mod.ps1迁移，禁止重新创建MMFreeLyrics。' }
    $recorder = Join-Path $mods 'DivaObsRecorder'
    if (-not $PackageOnly -and (Get-Process -Name DivaMegaMix -ErrorAction SilentlyContinue)) { throw '游戏仍在运行，未部署。' }
    [void](New-Item -ItemType Directory -Force $artifact)
    # 每次从空目录打包，避免旧版本已删除的文件残留在公开包里。
    $public = Join-Path $artifact 'public'
    if (Test-Path -LiteralPath $public) { Remove-Item -LiteralPath $public -Recurse -Force }
    $backup = Join-Path $root ('artifacts\deployment-backups\obs-recorder-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
    # 显式priority列表相当于加载白名单；独立DLL必须注册，不能仅复制文件。
    $loaderConfig = Join-Path $GameDirectory 'config.toml'
    $loaderOriginal = [IO.File]::ReadAllText($loaderConfig)
    $loaderUpdated = $loaderOriginal
    $priority = [regex]::Match($loaderOriginal, '(?ms)^priority\s*=\s*\[(?<items>.*?)\]')
    if ($priority.Success -and $priority.Groups['items'].Value.Trim().Length -gt 0 -and
        $priority.Groups['items'].Value -notmatch '["'']DivaObsRecorder["'']') {
        $items = $priority.Groups['items'].Value.TrimEnd()
        # 保持其它Mod的顺序；配套卡拉OK存在时把录制模块放在其后。
        if ($items.Contains('"DivaKaraoke"')) { $items = $items.Replace('"DivaKaraoke"', '"DivaKaraoke", "DivaObsRecorder"') }
        else { $items += $(if ($items.EndsWith(',')) { ' "DivaObsRecorder"' } else { ', "DivaObsRecorder"' }) }
        $replacement = 'priority = [' + $items + ']'
        $loaderUpdated = $loaderOriginal.Substring(0, $priority.Index) + $replacement + $loaderOriginal.Substring($priority.Index + $priority.Length)
    }
    $defaults = Join-Path $artifact 'defaults'
    [void](New-Item -ItemType Directory -Force $defaults)
    $utf8 = [Text.UTF8Encoding]::new($false)
    $oldSettings = Join-Path $old 'obs-tools.toml'
    $settingsSource = Join-Path $defaults 'obs-tools.toml'
    if (Test-Path -LiteralPath $oldSettings) { Copy-Item -LiteralPath $oldSettings -Destination $settingsSource -Force }
    else { [IO.File]::WriteAllText($settingsSource, "# 独立录制默认关闭，Ctrl+G选择后保存。`nenabled = false`nauto_record_pv = false`nauto_record_game = false`nretention_policy = 0`ndiscard_action = 0`n", $utf8) }
    $entries = @(
        @{ Relative='DivaKaraoke\DivaKaraoke.dll'; Source=Join-Path $root 'artifacts\obs-filter-build\karaoke\DivaKaraoke.dll'; Public=$false },
        @{ Relative='DivaKaraoke\DivaKaraoke.pdb'; Source=Join-Path $root 'artifacts\obs-filter-build\karaoke\DivaKaraoke.pdb'; Public=$false },
        @{ Relative='DivaKaraoke\docs\OBS_CONNECTOR.md'; Source=Join-Path $root 'docs\OBS_CONNECTOR.md'; Public=$false },
        @{ Relative='DivaObsRecorder\DivaObsRecorder.dll'; Source=Join-Path $root 'artifacts\obs-filter-build\recorder\DivaObsRecorder.dll'; Public=$true },
        @{ Relative='DivaObsRecorder\config.toml'; Source=Join-Path $root 'Source\recorder\config.toml'; Public=$true; Preserve=$true },
        @{ Relative='DivaObsRecorder\obs-tools.toml'; Source=$settingsSource; Public=$false; Preserve=$true },
        @{ Relative='DivaObsRecorder\tools\obs-helper.json'; Source=Join-Path $root 'artifacts\obs-filter-private\obs-helper.json'; Public=$false; Preserve=$true },
        @{ Relative='DivaObsRecorder\tools\obs_helper.py'; Source=Join-Path $root 'tools\obs_helper.py'; Public=$true },
        @{ Relative='DivaObsRecorder\tools\obs_attempts.py'; Source=Join-Path $root 'tools\obs_attempts.py'; Public=$true },
        @{ Relative='DivaObsRecorder\tools\obs-helper.example.json'; Source=Join-Path $root 'tools\obs-helper.example.json'; Public=$true },
        @{ Relative='DivaObsRecorder\tools\obs-requirements.txt'; Source=Join-Path $root 'tools\obs-requirements.txt'; Public=$true },
        @{ Relative='DivaObsRecorder\tools\start_obs_helper.cmd'; Source=Join-Path $root 'tools\start_obs_helper.cmd'; Public=$true },
        @{ Relative='DivaObsRecorder\使用说明.md'; Source=Join-Path $root 'docs\OBS_RECORDER_README.md'; Public=$true },
        @{ Relative='DivaObsRecorder\安装与配置教程.md'; Source=Join-Path $root 'docs\OBS_RECORDER_SETUP.md'; Public=$true },
        @{ Relative='DivaObsRecorder\AGENT_INSTALL.md'; Source=Join-Path $root 'docs\OBS_RECORDER_AGENT_INSTALL.md'; Public=$true },
        @{ Relative='DivaObsRecorder\THIRD_PARTY_NOTICES.md'; Source=Join-Path $root 'THIRD_PARTY_NOTICES.md'; Public=$true }
    )
    foreach ($file in Get-ChildItem (Join-Path $root 'tools\obs_runtime') -Recurse -File | Where-Object { $_.FullName -notmatch '__pycache__' -and $_.Extension -ne '.pyc' }) {
        $relative = $file.FullName.Substring((Join-Path $root 'tools\obs_runtime').Length + 1)
        $entries += @{ Relative='DivaObsRecorder\tools\obs_runtime\' + $relative; Source=$file.FullName; Public=$true }
    }
    $preserved = @{}
    foreach ($folder in @('fonts','lyrics')) {
        foreach ($file in Get-ChildItem -LiteralPath (Join-Path $old $folder) -Recurse -File) {
            $preserved[$file.FullName] = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash
        }
    }
    foreach ($file in Get-ChildItem -LiteralPath $old -File -Filter '*.toml') {
        $preserved[$file.FullName] = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash
    }
    # 独立面板位置属于用户布局，升级不覆盖，并纳入部署后的保护核验。
    $windowLayout = Join-Path $recorder 'obs-window.ini'
    if (Test-Path -LiteralPath $windowLayout) {
        $preserved[$windowLayout] = (Get-FileHash -LiteralPath $windowLayout -Algorithm SHA256).Hash
    }
    foreach ($entry in $entries) {
        $entry.Target = [IO.Path]::GetFullPath((Join-Path $mods $entry.Relative))
        if (-not $entry.Target.StartsWith($mods + '\', [StringComparison]::OrdinalIgnoreCase)) { throw '目标超出指定模组目录。' }
        if ($entry.Preserve -and (Test-Path -LiteralPath $entry.Target)) {
            $entry.Source = $entry.Target
            $preserved[$entry.Target] = (Get-FileHash -LiteralPath $entry.Target -Algorithm SHA256).Hash
        }
        $entry.Hash = (Get-FileHash -LiteralPath $entry.Source -Algorithm SHA256).Hash
        if (-not $PackageOnly -and (Test-Path -LiteralPath $entry.Target)) {
            $backupFile = Join-Path $backup $entry.Relative
            [void](New-Item -ItemType Directory -Force (Split-Path -Parent $backupFile))
            Copy-Item -LiteralPath $entry.Target -Destination $backupFile
            if ((Get-FileHash -LiteralPath $backupFile -Algorithm SHA256).Hash -ne (Get-FileHash -LiteralPath $entry.Target -Algorithm SHA256).Hash) { throw '备份校验失败。' }
        }
        if ($entry.Public) {
            $packageFile = Join-Path $artifact ('public\mods\' + $entry.Relative)
            [void](New-Item -ItemType Directory -Force (Split-Path -Parent $packageFile))
            Copy-Item -LiteralPath $entry.Source -Destination $packageFile -Force
        }
    }
    Compress-Archive -Path (Join-Path $artifact 'public\*') -DestinationPath (Join-Path $artifact 'DivaObsRecorder.zip') -Force
    if ($PackageOnly) { Write-Output ("仅打包完成：" + (Join-Path $artifact 'DivaObsRecorder.zip')); return }
    if (Get-Process -Name DivaMegaMix -ErrorAction SilentlyContinue) { throw '游戏重新启动，尚未替换文件。' }
    if ($loaderUpdated -ne $loaderOriginal) {
        [void](New-Item -ItemType Directory -Force $backup)
        Copy-Item -LiteralPath $loaderConfig -Destination (Join-Path $backup '游戏加载器config.toml')
        [IO.File]::WriteAllText($loaderConfig, $loaderUpdated, $utf8)
        if ([IO.File]::ReadAllText($loaderConfig) -ne $loaderUpdated) { throw '独立录制加载注册校验失败。' }
    }
    # 拆分前卡拉OK目录里的助手、连接配置和日志已由独立录制模块接管；校验备份后移出，避免玩家打开旧入口。
    $legacy = @('tools\start_obs_helper.cmd','tools\obs_helper.py','tools\obs-helper.json','tools\obs-helper.example.json',
        'tools\obs-requirements.txt','tools\obs-recordings.log','tools\obs-helper.stderr.log','tools\obs-helper.stdout.log',
        'tools\obs_runtime','obs-runtime.log')
    $legacyMoved = @()
    foreach ($relative in $legacy) {
        $source = Join-Path $old $relative
        if (-not (Test-Path -LiteralPath $source)) { continue }
        $target = Join-Path $backup ('DivaKaraoke-旧OBS残留\' + $relative)
        [void](New-Item -ItemType Directory -Force (Split-Path -Parent $target))
        Copy-Item -LiteralPath $source -Destination $target -Recurse -Force
        $pairs = @(if (Test-Path -LiteralPath $source -PathType Leaf) { [pscustomobject]@{ From=$source; To=$target } } else {
            Get-ChildItem -LiteralPath $source -Recurse -File | ForEach-Object { [pscustomobject]@{ From=$_.FullName; To=(Join-Path $target $_.FullName.Substring($source.Length + 1)) } } })
        foreach ($pair in $pairs) {
            if ((Get-FileHash -LiteralPath $pair.To -Algorithm SHA256).Hash -ne (Get-FileHash -LiteralPath $pair.From -Algorithm SHA256).Hash) { throw '旧OBS残留备份校验失败。' }
        }
        Remove-Item -LiteralPath $source -Recurse -Force
        $legacyMoved += $relative
    }
    foreach ($entry in $entries) {
        [void](New-Item -ItemType Directory -Force (Split-Path -Parent $entry.Target))
        if ($entry.Source -ne $entry.Target) { Copy-Item -LiteralPath $entry.Source -Destination $entry.Target -Force }
        if ((Get-FileHash -LiteralPath $entry.Target -Algorithm SHA256).Hash -ne $entry.Hash) { throw '安装文件哈希不一致。' }
    }
    foreach ($file in $preserved.Keys) {
        if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ne $preserved[$file]) { throw '用户配置、歌词或字体发生变化。' }
    }
    # 调试符号不参与运行，移至私有备份，不让管理器把它计入常驻Mod体积。
    $installedSymbols = Join-Path $recorder 'DivaObsRecorder.pdb'
    if (Test-Path -LiteralPath $installedSymbols) {
        $symbolBackup = Join-Path $backup 'DivaObsRecorder\DivaObsRecorder.pdb'
        [void](New-Item -ItemType Directory -Force (Split-Path -Parent $symbolBackup))
        $symbolHash = (Get-FileHash -LiteralPath $installedSymbols -Algorithm SHA256).Hash
        Copy-Item -LiteralPath $installedSymbols -Destination $symbolBackup -Force
        if ((Get-FileHash -LiteralPath $symbolBackup -Algorithm SHA256).Hash -ne $symbolHash) { throw '符号文件备份核验失败。' }
        Remove-Item -LiteralPath $installedSymbols
    }
    $record = [ordered]@{ status='DEPLOYMENT VERIFIED'; time=(Get-Date -Format 'yyyy-MM-dd HH:mm:ss'); backup=$backup;
        files=@($entries | ForEach-Object { @{ relative=$_.Relative; sha256=$_.Hash; public=$_.Public } });
        preserved_count=$preserved.Count; preserved=$preserved; in_game='IN-GAME VERIFICATION REQUIRED';
        settings_note='优先保留独立模块已有设置、私有连接配置和窗口布局；缺失时迁移旧设置或使用关闭默认值，未修改OBS服务';
        private_config_packaged=$false; legacy_karaoke_obs_moved=$legacyMoved; loader_registration_changed=($loaderUpdated -ne $loaderOriginal);
        loader_config_sha256=(Get-FileHash -LiteralPath $loaderConfig -Algorithm SHA256).Hash }
    [IO.File]::WriteAllText((Join-Path $artifact 'deployment.json'), ($record | ConvertTo-Json -Depth 7), $utf8)
    Write-Output "独立录制安装完成：$($entries.Count)份文件哈希一致，$($preserved.Count)份配置/歌词/字体保持。"
    if ($legacyMoved.Count) { Write-Output "卡拉OK目录旧OBS残留已移入备份：$($legacyMoved -join '、')" }
    Write-Output "旧文件备份：$backup"
} catch {
    Write-Error ("独立录制部署未完成：" + $_.Exception.Message)
    exit 1
}
