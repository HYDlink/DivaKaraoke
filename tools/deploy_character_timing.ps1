#requires -Version 7.0
# 第三版实验交付：统一备份并部署DLL、已校验时间及配套脚本，保留用户设置。
param(
    # 游戏安装目录参数：明确限定本机目标，不改变加载器或其他Mod。
    [string]$GameDirectory = 'E:\SteamLibrary\steamapps\common\Hatsune Miku Project DIVA Mega Mix Plus',
    # 已验证产物目录参数：相对项目根目录，兼容旧单曲归档与新全库交付。
    [string]$ArtifactDirectory = 'artifacts\v3-library',
    # 试用开关参数：只改变逐字开关，原配置及其余字段完整备份并保持。
    [switch]$EnableCharacterTiming
)
$ErrorActionPreference = 'Stop'
$projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$artifactRoot = [IO.Path]::GetFullPath((Join-Path $projectRoot $ArtifactDirectory))
if (-not $artifactRoot.StartsWith($projectRoot+'\',[StringComparison]::OrdinalIgnoreCase)) { throw '产物目录超出项目根目录。' }
$cacheRoot = Join-Path $artifactRoot 'export\cache'
$modRoot = Join-Path (Resolve-Path -LiteralPath $GameDirectory).Path 'mods\MMFreeLyrics'
if (Get-Process -Name DivaMegaMix -ErrorAction SilentlyContinue) { throw '游戏正在运行，请正常退出后再部署；未替换DLL。' }
$manifest = Get-Content -LiteralPath (Join-Path $cacheRoot 'export-manifest.json') -Raw -Encoding UTF8 | ConvertFrom-Json
if ($manifest.schema_version -ne 4) { throw '缺少已校验的版本4时间缓存。' }
$entries = @(
    @{Relative='MMFreeLyrics.dll';Source=(Join-Path $artifactRoot 'build\MMFreeLyrics.dll')},
    @{Relative='MMFreeLyrics.pdb';Source=(Join-Path $artifactRoot 'build\MMFreeLyrics.pdb')}
    @{Relative='docs\CHARACTER_TIMING_COVERAGE.md';Source=(Join-Path $artifactRoot 'coverage.md')}
)
foreach ($relative in @('scripts\export_lyrics.py','scripts\build_character_timeline.py','scripts\character_timing_format.py',
    'scripts\build_singer_timeline.py','scripts\extract_native_lyric_timeline.py','scripts\furigana_alignment.py','scripts\learn_mouth_profiles.py','scripts\summarize_character_timing.py',
    'scripts\mouth_event_model.py','scripts\compare_character_timing.py','scripts\audit_adjacent_mouth_boundaries.py',
    'tools\build_character_timing.cmd','tools\deploy_character_timing.ps1',
    'docs\CHARACTER_TIMING_USAGE.md','docs\CHARACTER_TIMING_FORMAT.md','docs\CHARACTER_TIMING_LIBRARY.md','docs\CHARACTER_TIMING_ITERATION_2.md','docs\CHARACTER_TIMING_ITERATION_3.md')) {
    $entries += @{Relative=$relative;Source=(Join-Path $projectRoot $relative)}
}
# 现有安装缓存由第二阶段保留，只同步新增时间与清单；旧源文件若变化则停止以免覆盖现场。
foreach ($file in Get-ChildItem -LiteralPath $cacheRoot -File) {
    if ($file.Name -match '^PV[0-9]+\.timing\.(tsv|audit\.json)$' -or $file.Name -in @('export-manifest.json','mouth-profiles.json')) {
        $entries += @{Relative=('artifacts\exported-lyrics\cache\'+$file.Name);Source=$file.FullName}
    } elseif ($file.Name -match '^PV[0-9]+\.(json|srt|ruby\.tsv|ruby\.audit\.json|singers\.tsv|singers\.audit\.json|singers\.md)$') {
        $installedCache = Join-Path $modRoot ('artifacts\exported-lyrics\cache\'+$file.Name)
        if (-not (Test-Path -LiteralPath $installedCache) -or
            (Get-FileHash -LiteralPath $file.FullName).Hash -ne (Get-FileHash -LiteralPath $installedCache).Hash) {
            throw ('现场成功缓存已变化，停止覆盖：'+$file.Name)
        }
    }
}
$preserved = @{}
foreach ($relative in @('config.toml','freelyrics.toml','singer-colors.toml','audio-tools.toml','obs-tools.toml')) {
    $path = Join-Path $modRoot $relative
    if (Test-Path -LiteralPath $path) { $preserved[$relative] = (Get-FileHash -LiteralPath $path).Hash }
}
$packageRoot = Join-Path $artifactRoot 'package'
$backupRoot = Join-Path $projectRoot ('artifacts\deployment-backups\v3-library-'+(Get-Date -Format 'yyyyMMdd-HHmmss'))
foreach ($entry in $entries) {
    $entry.Hash = (Get-FileHash -LiteralPath $entry.Source -Algorithm SHA256).Hash
    $entry.Target = [IO.Path]::GetFullPath((Join-Path $modRoot $entry.Relative))
    if (-not $entry.Target.StartsWith($modRoot+'\',[StringComparison]::OrdinalIgnoreCase)) { throw '部署目标超出指定Mod目录。' }
    $packed = Join-Path $packageRoot $entry.Relative
    [void](New-Item -ItemType Directory -Force -Path (Split-Path -Parent $packed))
    Copy-Item -LiteralPath $entry.Source -Destination $packed -Force
}
$backupNames = @($entries | ForEach-Object {$_.Relative}) + @('lyrics\export-install-manifest.json') + @($preserved.Keys)
foreach ($song in $manifest.entries) { foreach ($file in $song.files) { $backupNames += 'lyrics\'+$file.file } }
foreach ($relative in $backupNames | Sort-Object -Unique) {
    $source = [IO.Path]::GetFullPath((Join-Path $modRoot $relative))
    if (-not $source.StartsWith($modRoot+'\',[StringComparison]::OrdinalIgnoreCase)) { throw '备份源路径超出指定Mod目录。' }
    if (Test-Path -LiteralPath $source -PathType Leaf) {
        $destination = Join-Path $backupRoot $relative
        [void](New-Item -ItemType Directory -Force -Path (Split-Path -Parent $destination))
        Copy-Item -LiteralPath $source -Destination $destination
        if ((Get-FileHash -LiteralPath $source).Hash -ne (Get-FileHash -LiteralPath $destination).Hash) { throw '旧文件备份校验失败。' }
    }
}
if (Get-Process -Name DivaMegaMix -ErrorAction SilentlyContinue) { throw '游戏刚刚启动，备份已保存，尚未替换。' }
& python (Join-Path $projectRoot 'scripts\export_lyrics.py') --output-dir (Split-Path -Parent $cacheRoot) --install-only --install-dir (Join-Path $modRoot 'lyrics')
if ($LASTEXITCODE -ne 0) { throw '歌词成套安装保护未通过，DLL尚未替换。' }
if (Get-Process -Name DivaMegaMix -ErrorAction SilentlyContinue) { throw '安装数据后游戏启动，DLL尚未替换，请退出后重试。' }
foreach ($entry in $entries) {
    [void](New-Item -ItemType Directory -Force -Path (Split-Path -Parent $entry.Target))
    Copy-Item -LiteralPath $entry.Source -Destination $entry.Target -Force
    if ((Get-FileHash -LiteralPath $entry.Target).Hash -ne $entry.Hash) { throw ('部署哈希不符：'+$entry.Relative) }
}
$runtimeCount = 0
foreach ($song in $manifest.entries) { foreach ($file in $song.files) {
    $runtimeCount++
    if ((Get-FileHash -LiteralPath (Join-Path $modRoot ('lyrics\'+$file.file))).Hash.ToLowerInvariant() -ne $file.sha256.ToLowerInvariant()) {
        throw ('安装数据核对失败：'+$file.file)
    }
    $packed = Join-Path $packageRoot ('lyrics\'+$file.file)
    [void](New-Item -ItemType Directory -Force -Path (Split-Path -Parent $packed))
    Copy-Item -LiteralPath (Join-Path $cacheRoot $file.file) -Destination $packed -Force
} }
$configurationChange = $null
if ($EnableCharacterTiming) {
    $settingsPath = Join-Path $modRoot 'freelyrics.toml'
    $oldSettings = [IO.File]::ReadAllText($settingsPath)
    $pattern = '(?m)^(characterTimingEnabled[ \t]*=[ \t]*)(?:false|true)([ \t]*\r?)$'
    if (-not [regex]::IsMatch($oldSettings,$pattern)) { throw '未找到唯一可识别的逐字配置字段，不改其他设置。' }
    if ([regex]::Matches($oldSettings,$pattern).Count -ne 1) { throw '逐字配置字段不唯一，拒绝写入。' }
    $newSettings = [regex]::Replace($oldSettings,$pattern,'${1}true${2}')
    $beforeHash = (Get-FileHash -LiteralPath $settingsPath).Hash
    [IO.File]::WriteAllText($settingsPath,$newSettings,[Text.UTF8Encoding]::new($false))
    if ([IO.File]::ReadAllText($settingsPath) -cne $newSettings) { throw '逐字配置写入校验失败。' }
    $preserved['freelyrics.toml'] = (Get-FileHash -LiteralPath $settingsPath).Hash
    $configurationChange = @{field='characterTimingEnabled';value=$true;before_sha256=$beforeHash;after_sha256=$preserved['freelyrics.toml']}
}
foreach ($relative in $preserved.Keys) {
    if ((Get-FileHash -LiteralPath (Join-Path $modRoot $relative)).Hash -ne $preserved[$relative]) { throw ('用户配置意外变化：'+$relative) }
}
$record = @{status='DEPLOYMENT VERIFIED';stage='第三版全曲库口型代理验收';backup=$backupRoot;
    game_running=$false;runtime_files=$runtimeCount;preserved_settings=$preserved;
    dll_sha256=(Get-FileHash -LiteralPath (Join-Path $modRoot 'MMFreeLyrics.dll')).Hash;
    files=@($entries | ForEach-Object {@{relative=$_.Relative;sha256=$_.Hash;target=$_.Target}});
    vocal_precision='NOT VERIFIED';default_enabled=$false;enabled_for_test=$EnableCharacterTiming.IsPresent;configuration_change=$configurationChange}
$record | ConvertTo-Json -Depth 9 | Set-Content -Encoding UTF8 -LiteralPath (Join-Path $artifactRoot 'deployment.json')
Compress-Archive -Path (Join-Path $packageRoot '*') -DestinationPath (Join-Path $artifactRoot 'DivaLyrics-V3-Library-Experimental.zip') -Force
Write-Output ('第三版实验部署通过：'+$runtimeCount+'份运行数据哈希一致，用户配置保持。')
Write-Output ('备份目录：'+$backupRoot)
Write-Output '在Lyric面板启用实验逐字填唱；真实发声精度仍需验收。'
