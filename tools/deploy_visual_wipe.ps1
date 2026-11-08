#requires -Version 7.0
param(
    # 本轮产物目录参数：必须包含通过验证的构建与自有视觉报告。
    [string]$ArtifactDirectory = 'D:\Work\Projects\VibeCoding\DivaKaraOkeLyrics\artifacts\visual-wipe-20261027',
    # 游戏目录参数：仅部署该游戏的MMFreeLyrics。
    [string]$GameDirectory = 'E:\SteamLibrary\steamapps\common\Hatsune Miku Project DIVA Mega Mix Plus'
)
$ErrorActionPreference='Stop'
$project=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$artifact=[IO.Path]::GetFullPath($ArtifactDirectory)
if (-not $artifact.StartsWith((Join-Path $project 'artifacts')+'\',[StringComparison]::OrdinalIgnoreCase)) { throw '产物目录越界。' }
$mod=Join-Path $GameDirectory 'mods\MMFreeLyrics'
if (Get-Process -Name DivaMegaMix -ErrorAction SilentlyContinue) { throw 'DIVA仍运行，未替换文件。' }
$validation=Get-Content (Join-Path $artifact 'validation.json') -Raw -Encoding UTF8 | ConvertFrom-Json
if ($validation.comparisons.Count -ne 12) { throw '尚未完成六组两分辨率连续对照。' }
$preserved=@{}
foreach ($file in Get-ChildItem -LiteralPath $mod -File -Recurse) {
    if ($file.FullName.StartsWith((Join-Path $mod 'lyrics')+'\',[StringComparison]::OrdinalIgnoreCase) -or $file.Extension -in @('.ttf','.otf','.ttc') -or $file.Name -in @('config.toml','singer-colors.toml','audio-tools.toml','obs-tools.toml')) {
        $preserved[$file.FullName]=(Get-FileHash -LiteralPath $file.FullName).Hash
    }
}
$files=@()
foreach ($name in @('MMFreeLyrics.dll','MMFreeLyrics.pdb')) { $files+=@{relative=$name;source=(Join-Path $artifact ('build\'+$name))} }
$files+=@{relative='docs\VISUAL_WIPE_POSTPROCESS.md';source=(Join-Path $project 'docs\VISUAL_WIPE_POSTPROCESS.md')}
$files+=@{relative='docs\VISUAL_WIPE_COVERAGE.md';source=(Join-Path $artifact 'visual-coverage.md')}
$settings=Join-Path $mod 'freelyrics.toml';$old=[IO.File]::ReadAllText($settings)
$pattern='(?m)^visualWipePostprocessEnabled[ \t]*=[ \t]*(?:true|false)[ \t]*\r?$'
if ([regex]::Matches($old,$pattern).Count -gt 1) { throw '视觉配置重复，停止。' }
$updated=if ([regex]::IsMatch($old,$pattern)) { [regex]::Replace($old,$pattern,'visualWipePostprocessEnabled = true') } else { $old+"`r`nvisualWipePostprocessEnabled = true`r`n" }
$config=Join-Path $artifact 'freelyrics.generated.toml';[IO.File]::WriteAllText($config,$updated,[Text.UTF8Encoding]::new($false))
$files+=@{relative='freelyrics.toml';source=$config}
$backup=Join-Path $project ('artifacts\deployment-backups\visual-wipe-'+(Get-Date -Format 'yyyyMMdd-HHmmss'))
$package=Join-Path $artifact 'package'
foreach ($file in $files) {
    $file.target=[IO.Path]::GetFullPath((Join-Path $mod $file.relative))
    if (-not $file.target.StartsWith($mod+'\',[StringComparison]::OrdinalIgnoreCase)) { throw '部署目标越界。' }
    $file.hash=(Get-FileHash -LiteralPath $file.source).Hash
    if (Test-Path -LiteralPath $file.target) {
        $saved=Join-Path $backup $file.relative;[void](New-Item -ItemType Directory -Force -Path (Split-Path $saved));Copy-Item -LiteralPath $file.target -Destination $saved
        if ((Get-FileHash -LiteralPath $saved).Hash -ne (Get-FileHash -LiteralPath $file.target).Hash) { throw '旧文件备份失败。' }
    }
    $packed=Join-Path $package $file.relative;[void](New-Item -ItemType Directory -Force -Path (Split-Path $packed));Copy-Item -LiteralPath $file.source -Destination $packed -Force
}
if (Get-Process -Name DivaMegaMix -ErrorAction SilentlyContinue) { throw '游戏重新启动，备份完成但未替换。' }
foreach ($file in $files) {
    [void](New-Item -ItemType Directory -Force -Path (Split-Path $file.target));Copy-Item -LiteralPath $file.source -Destination $file.target -Force
    if ((Get-FileHash -LiteralPath $file.target).Hash -ne $file.hash) { throw '部署哈希失配。' }
}
foreach ($path in $preserved.Keys) { if ((Get-FileHash -LiteralPath $path).Hash -ne $preserved[$path]) { throw '原歌词、字体或配置发生变化。' } }
Compress-Archive -Path (Join-Path $package '*') -DestinationPath (Join-Path $artifact 'DivaLyrics-VisualWipe.zip') -Force
@{status='DEPLOYMENT VERIFIED';files=$files;backup=$backup;preserved=$preserved;config_change='仅新增/启用visualWipePostprocessEnabled';milikara_dependency=$false;listening='未人工听验'} | ConvertTo-Json -Depth 8 | Set-Content -Encoding UTF8 (Join-Path $artifact 'deployment.json')
Write-Output ('局部视觉平滑已全局启用，原始歌词和A/B/MiliKara旁路全部保持；备份：'+$backup)
