#requires -Version 7.0
param(
    # 游戏目录参数：只部署对应Mod，不写入其它Mod或音频资源。
    [string]$GameDirectory = 'E:\SteamLibrary\steamapps\common\Hatsune Miku Project DIVA Mega Mix Plus',
    # 独立产物目录参数：默认旧批次，可明确指定本轮已验证的候选与统一构建。
    [string]$ArtifactDirectory = ''
)
$ErrorActionPreference = 'Stop'
$project = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$artifact = if ($ArtifactDirectory) { [IO.Path]::GetFullPath($ArtifactDirectory) } else { Join-Path $project 'artifacts\audio-plan-b\game-preview' }
if (-not $artifact.StartsWith((Join-Path $project 'artifacts')+'\',[StringComparison]::OrdinalIgnoreCase)) { throw '候选目录必须位于项目artifacts内。' }
$mod = Join-Path $GameDirectory 'mods\MMFreeLyrics'
if (Get-Process -Name DivaMegaMix -ErrorAction SilentlyContinue) { throw '游戏正在运行，请正常退出；未替换文件。' }
$manifest = Get-Content (Join-Path $artifact 'preview-manifest.json') -Raw -Encoding UTF8 | ConvertFrom-Json
if ($manifest.songs -ne 309) { throw '缺少309首已验证方案B候选。' }
$files = @(
    @{relative='MMFreeLyrics.dll';source=(Join-Path $artifact 'build\MMFreeLyrics.dll')},
    @{relative='MMFreeLyrics.pdb';source=(Join-Path $artifact 'build\MMFreeLyrics.pdb')},
    @{relative='docs\AUDIO_PLAN_B_RUNBOOK.md';source=(Join-Path $project 'docs\AUDIO_PLAN_B_RUNBOOK.md')},
    @{relative='docs\AUDIO_PLAN_B_COVERAGE.md';source=(Join-Path $project 'artifacts\audio-plan-b\coverage.md')}
)
$aHashes = @{}
# 显示约束说明与全库审计在存在时一同交付，候选和实际显示粒度分别说明。
if (Test-Path -LiteralPath (Join-Path $artifact '..\display-coverage.md')) {
    $files += @{relative='docs\AUDIO_CHARACTER_DISPLAY.md';source=(Join-Path $project 'docs\AUDIO_CHARACTER_DISPLAY.md')}
    $files += @{relative='docs\AUDIO_CHARACTER_DISPLAY_COVERAGE.md';source=(Join-Path $artifact '..\display-coverage.md')}
}
foreach ($song in $manifest.records) {
    $prefix = 'PV{0:D3}' -f [int]$song.pv_id
    foreach ($suffix in @('.srt','.ruby.tsv')) {
        $source = Join-Path $artifact ('cache\'+$prefix+$suffix)
        $target = Join-Path $mod ('lyrics\'+$prefix+$suffix)
        if ((Get-FileHash -LiteralPath $source).Hash -ne (Get-FileHash -LiteralPath $target).Hash) { throw ('现场歌词已改变：'+$prefix+$suffix) }
    }
    $aPath = Join-Path $mod ('lyrics\'+$prefix+'.timing.tsv')
    $aHashes[$aPath] = (Get-FileHash -LiteralPath $aPath).Hash
    $source = Join-Path $artifact ('cache\'+$song.file)
    if ((Get-FileHash -LiteralPath $source).Hash.ToLowerInvariant() -ne $song.sha256) { throw ('B候选变化：'+$prefix) }
    $files += @{relative=('lyrics\'+$prefix+'.timing.audio.tsv');source=$source}
}
$settings = Join-Path $mod 'freelyrics.toml'
$old = [IO.File]::ReadAllText($settings)
$pattern = '(?m)^audioCharacterTimingEnabled[ \t]*=[ \t]*(?:true|false)[ \t]*\r?$'
if ([regex]::Matches($old,$pattern).Count -gt 1) { throw 'A/B配置重复，停止。' }
$updated = if ([regex]::IsMatch($old,$pattern)) { [regex]::Replace($old,$pattern,'audioCharacterTimingEnabled = true') } else { $old+"`r`naudioCharacterTimingEnabled = true`r`n" }
$generated = Join-Path $artifact 'freelyrics.generated.toml'
[IO.File]::WriteAllText($generated,$updated,[Text.UTF8Encoding]::new($false))
$files += @{relative='freelyrics.toml';source=$generated}
$preserved = @{}
foreach ($name in @('config.toml','singer-colors.toml','audio-tools.toml','obs-tools.toml')) {
    $path = Join-Path $mod $name
    if (Test-Path -LiteralPath $path) { $preserved[$path] = (Get-FileHash -LiteralPath $path).Hash }
}
$backup = Join-Path $project ('artifacts\deployment-backups\audio-plan-b-'+(Get-Date -Format 'yyyyMMdd-HHmmss'))
$package = Join-Path $artifact 'package'
foreach ($file in $files) {
    $file.target = [IO.Path]::GetFullPath((Join-Path $mod $file.relative))
    if (-not $file.target.StartsWith($mod+'\',[StringComparison]::OrdinalIgnoreCase)) { throw '部署路径越界。' }
    $file.hash = (Get-FileHash -LiteralPath $file.source).Hash
    if (Test-Path -LiteralPath $file.target) {
        $saved = Join-Path $backup $file.relative
        [void](New-Item -ItemType Directory -Force -Path (Split-Path $saved))
        Copy-Item -LiteralPath $file.target -Destination $saved
        if ((Get-FileHash -LiteralPath $saved).Hash -ne (Get-FileHash -LiteralPath $file.target).Hash) { throw '备份核对失败。' }
    }
    $packed = Join-Path $package $file.relative
    [void](New-Item -ItemType Directory -Force -Path (Split-Path $packed))
    Copy-Item -LiteralPath $file.source -Destination $packed -Force
}
if (Get-Process -Name DivaMegaMix -ErrorAction SilentlyContinue) { throw '游戏已启动，备份完成但未部署，请正常退出。' }
foreach ($file in $files) {
    [void](New-Item -ItemType Directory -Force -Path (Split-Path $file.target))
    Copy-Item -LiteralPath $file.source -Destination $file.target -Force
    if ((Get-FileHash -LiteralPath $file.target).Hash -ne $file.hash) { throw ('部署核对失败：'+$file.relative) }
}
foreach ($path in $aHashes.Keys) { if ((Get-FileHash -LiteralPath $path).Hash -ne $aHashes[$path]) { throw '方案A被意外改变。' } }
foreach ($path in $preserved.Keys) { if ((Get-FileHash -LiteralPath $path).Hash -ne $preserved[$path]) { throw '用户其它配置被改变。' } }
Compress-Archive -Path (Join-Path $package '*') -DestinationPath (Join-Path $artifact 'DivaLyrics-AudioPlanB-Preview.zip') -Force
@{status='DEPLOYMENT VERIFIED';songs=309;preview_lines=$manifest.preview_lines;backup=$backup;files=$files;
  a_file_hashes=$aHashes;preserved=$preserved;config_change='仅新增/开启audioCharacterTimingEnabled';acoustic_accuracy='NOT VERIFIED'} |
  ConvertTo-Json -Depth 8 | Set-Content -Encoding UTF8 (Join-Path $artifact 'deployment.json')
Write-Output ('方案B已部署309首、'+$manifest.preview_lines+'行游戏试验候选；A数据完整保持，可曲中切回。')
Write-Output ('备份：'+$backup)
if ($null -ne $manifest.display_timed) { Write-Output ('其中实际逐字显示'+$manifest.display_timed+'行；窗口不足行另列连续整句。') }
