#requires -Version 7.0
param(
    # 本轮产物目录参数：统一DLL、候选时间文件及审计必须来自同一批次。
    [string]$ArtifactDirectory = '',
    # 游戏目录参数：只操作明确授权的MMFreeLyrics Mod。
    [string]$GameDirectory = 'E:\SteamLibrary\steamapps\common\Hatsune Miku Project DIVA Mega Mix Plus'
)
$ErrorActionPreference = 'Stop'
$project = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$artifact = if ($ArtifactDirectory) { [IO.Path]::GetFullPath($ArtifactDirectory) } else { Join-Path $project 'artifacts\timing-patterns-20261028' }
if (-not $artifact.StartsWith((Join-Path $project 'artifacts')+'\',[StringComparison]::OrdinalIgnoreCase)) { throw '产物目录越界。' }
$mod = [IO.Path]::GetFullPath((Join-Path $GameDirectory 'mods\MMFreeLyrics'))
if (Get-Process -Name DivaMegaMix -ErrorAction SilentlyContinue) { throw '游戏正在运行，未替换；请正常退出。' }
$patch = Get-Content -LiteralPath (Join-Path $artifact 'game-preview\patch-manifest.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$files = @()
foreach ($name in @('MMFreeLyrics.dll','MMFreeLyrics.pdb')) { $files += @{relative=$name;source=(Join-Path $artifact ('build\'+$name))} }
$files += @{relative='docs\TIMING_PATTERN_REPAIR.md';source=(Join-Path $project 'docs\TIMING_PATTERN_REPAIR.md')}
# 本轮完整读音修复批次同步安装对应说明，避免只交付旧时间异常文档。
if (Test-Path -LiteralPath (Join-Path $artifact 'number-regression.json')) {
    $files += @{relative='docs\AUDIO_NUMBER_TIMING.md';source=(Join-Path $project 'docs\AUDIO_NUMBER_TIMING.md')}
}
if (Test-Path -LiteralPath (Join-Path $artifact 'reading-regression.json')) {
    $files += @{relative='docs\B_UNMATCHED_REPAIR.md';source=(Join-Path $project 'docs\B_UNMATCHED_REPAIR.md')}
}
foreach ($pv in $patch.changed_songs) {
    $prefix = 'PV{0:D3}' -f [int]$pv
    foreach ($suffix in @('.srt','.ruby.tsv')) {
        if ((Get-FileHash -LiteralPath (Join-Path $artifact ('game-preview\cache\'+$prefix+$suffix))).Hash -ne
            (Get-FileHash -LiteralPath (Join-Path $mod ('lyrics\'+$prefix+$suffix))).Hash) { throw ('歌词绑定已改变：'+$prefix) }
    }
    $files += @{relative=('lyrics\'+$prefix+'.timing.audio.tsv');source=(Join-Path $artifact ('game-preview\cache\'+$prefix+'.timing.tsv'))}
}
$targets = @{}
foreach ($file in $files) {
    $file.target = [IO.Path]::GetFullPath((Join-Path $mod $file.relative))
    if (-not $file.target.StartsWith($mod+'\',[StringComparison]::OrdinalIgnoreCase)) { throw '目标路径越界。' }
    $file.sha256 = (Get-FileHash -LiteralPath $file.source).Hash
    $targets[$file.target] = $true
}
$preserved = @{}
foreach ($file in Get-ChildItem -LiteralPath $mod -File -Recurse) {
    if (-not $targets.ContainsKey($file.FullName)) { $preserved[$file.FullName] = (Get-FileHash -LiteralPath $file.FullName).Hash }
}
$backup = Join-Path $project ('artifacts\deployment-backups\timing-patterns-'+(Get-Date -Format 'yyyyMMdd-HHmmss'))
$package = Join-Path $artifact 'package'
foreach ($file in $files) {
    if (Test-Path -LiteralPath $file.target) {
        $saved = Join-Path $backup $file.relative
        [void](New-Item -ItemType Directory -Force -Path (Split-Path $saved))
        Copy-Item -LiteralPath $file.target -Destination $saved
        if ((Get-FileHash -LiteralPath $saved).Hash -ne (Get-FileHash -LiteralPath $file.target).Hash) { throw '备份校验失败。' }
    }
    $packed = Join-Path $package $file.relative
    [void](New-Item -ItemType Directory -Force -Path (Split-Path $packed))
    Copy-Item -LiteralPath $file.source -Destination $packed -Force
}
if (Get-Process -Name DivaMegaMix -ErrorAction SilentlyContinue) { throw '游戏已重新启动，已备份但未替换。' }
foreach ($file in $files) {
    [void](New-Item -ItemType Directory -Force -Path (Split-Path $file.target))
    Copy-Item -LiteralPath $file.source -Destination $file.target -Force
    if ((Get-FileHash -LiteralPath $file.target).Hash -ne $file.sha256) { throw ('部署核对失败：'+$file.relative) }
}
foreach ($path in $preserved.Keys) { if ((Get-FileHash -LiteralPath $path).Hash -ne $preserved[$path]) { throw ('保留文件发生变化：'+$path) } }
Compress-Archive -Path (Join-Path $package '*') -DestinationPath (Join-Path $artifact 'DivaLyrics-TimingPatternRepair.zip') -Force
@{status='部署及SHA核对通过';backup=$backup;files=$files;preserved=$preserved;changed_songs=$patch.changed_songs;acoustic_accuracy='声音仍需实机验收'} |
    ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $artifact 'deployment.json') -Encoding UTF8
Write-Output ('部署完成：统一DLL及'+$patch.changed_songs.Count+'首时间旁路修复；配置、其它歌词、字体和音频保持。')
Write-Output ('备份：'+$backup)
