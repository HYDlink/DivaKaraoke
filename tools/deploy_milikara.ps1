# 本地候选目录参数：必须位于本项目隔离产物目录。
param([string]$Candidate = 'artifacts\milikara\candidate\cache')
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$project = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$artifact = Join-Path $project 'artifacts\milikara'
$cache = [IO.Path]::GetFullPath((Join-Path $project $Candidate))
if (-not $cache.StartsWith($artifact+'\',[StringComparison]::OrdinalIgnoreCase)) { throw '候选目录不在隔离产物范围。' }
$mod = 'E:\SteamLibrary\steamapps\common\Hatsune Miku Project DIVA Mega Mix Plus\mods\MMFreeLyrics'
if (Get-Process -Name DivaMegaMix -ErrorAction SilentlyContinue) { throw '游戏正在运行，请正常退出后重新同步；不会强制结束游戏。' }
$preserved = @{}
foreach ($path in Get-ChildItem -LiteralPath (Join-Path $mod 'lyrics') -File) {
    if ($path.Name -notlike '*.timing.milikara.tsv') { $preserved[$path.FullName] = (Get-FileHash -LiteralPath $path.FullName).Hash }
}
foreach ($name in @('config.toml','freelyrics.toml','singer-colors.toml','audio-tools.toml','obs-tools.toml')) {
    $path = Join-Path $mod $name
    if (Test-Path -LiteralPath $path) { $preserved[$path] = (Get-FileHash -LiteralPath $path).Hash }
}
$files = @()
foreach ($name in @('MMFreeLyrics.dll','MMFreeLyrics.pdb')) {
    $files += @{relative=$name;source=(Join-Path $artifact ('build\'+$name))}
}
foreach ($audit in Get-ChildItem -LiteralPath $cache -Filter '*.milikara.audit.json') {
    $song = Get-Content -LiteralPath $audit.FullName -Encoding UTF8 -Raw | ConvertFrom-Json
    $prefix = 'PV{0:000}' -f [int]$song.pv_id
    foreach ($suffix in @('.srt','.ruby.tsv')) {
        $sourceHash = (Get-FileHash -LiteralPath (Join-Path $cache ($prefix+$suffix))).Hash
        $targetHash = (Get-FileHash -LiteralPath (Join-Path $mod ('lyrics\'+$prefix+$suffix))).Hash
        if ($sourceHash -ne $targetHash) {
            throw ('现场正文或Ruby与候选不同，停止：'+$prefix)
        }
    }
    $source = Join-Path $cache ($prefix+'.timing.tsv')
    if ((Get-FileHash -LiteralPath $source).Hash.ToLowerInvariant() -ne $song.sha256) { throw '候选文件哈希与审计不同。' }
    $files += @{relative=('lyrics\'+$prefix+'.timing.milikara.tsv');source=$source}
}
if ($files.Count -lt 3) { throw '没有可部署候选。' }
$entryRoot = Join-Path $artifact 'entries'
[void](New-Item -ItemType Directory -Force -Path $entryRoot)
foreach ($name in @('run_milikara.cmd','sync_milikara.cmd')) {
    $forward = "@echo off`r`nchcp 65001 >nul`r`ncall `"$project\tools\$name`" %*`r`n"
    $source = Join-Path $entryRoot $name
    [IO.File]::WriteAllText($source,$forward,[Text.UTF8Encoding]::new($false))
    $files += @{relative=('tools\'+$name);source=$source}
}
$backup = Join-Path $project ('artifacts\deployment-backups\milikara-'+(Get-Date -Format 'yyyyMMdd-HHmmss'))
$package = Join-Path $artifact ('packages\'+(Get-Date -Format 'yyyyMMdd-HHmmss'))
foreach ($file in $files) {
    $file.target = [IO.Path]::GetFullPath((Join-Path $mod $file.relative))
    if (-not $file.target.StartsWith($mod+'\',[StringComparison]::OrdinalIgnoreCase)) { throw '部署目标越界。' }
    $file.hash = (Get-FileHash -LiteralPath $file.source).Hash
    $file.existed = Test-Path -LiteralPath $file.target
    if ($file.existed) {
        $saved = Join-Path $backup $file.relative
        [void](New-Item -ItemType Directory -Force -Path (Split-Path $saved))
        Copy-Item -LiteralPath $file.target -Destination $saved
        $savedHash = (Get-FileHash -LiteralPath $saved).Hash
        $oldHash = (Get-FileHash -LiteralPath $file.target).Hash
        if ($savedHash -ne $oldHash) { throw '旧文件备份核验失败。' }
    }
    $packed = Join-Path $package $file.relative
    [void](New-Item -ItemType Directory -Force -Path (Split-Path $packed))
    Copy-Item -LiteralPath $file.source -Destination $packed
}
if (Get-Process -Name DivaMegaMix -ErrorAction SilentlyContinue) { throw '游戏已启动，已备份但未替换，请正常退出后重试。' }
foreach ($file in $files) {
    [void](New-Item -ItemType Directory -Force -Path (Split-Path $file.target))
    Copy-Item -LiteralPath $file.source -Destination $file.target -Force
    if ((Get-FileHash -LiteralPath $file.target).Hash -ne $file.hash) { throw ('部署SHA核验失败：'+$file.relative) }
}
foreach ($path in $preserved.Keys) {
    if ((Get-FileHash -LiteralPath $path).Hash -ne $preserved[$path]) { throw ('保留文件发生变化：'+$path) }
}
$zip = $package+'.zip'
Compress-Archive -Path (Join-Path $package '*') -DestinationPath $zip
$record = @{backup=$backup;package=$package;zip=$zip;zip_sha256=(Get-FileHash -LiteralPath $zip).Hash;files=$files;preserved=$preserved;game_running=$false;game_verified=$false;default_selection='原A/B保持，MiliKara由用户开关选择'}
$record | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath (Join-Path $artifact 'deployment.json') -Encoding UTF8
Write-Output ('已备份并部署'+$files.Count+'份文件；原A/B和配置哈希全部保持。')
Write-Output ('备份目录：'+$backup)
