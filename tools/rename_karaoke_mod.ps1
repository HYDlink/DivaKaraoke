#requires -Version 7.0
# 将旧卡拉OK安装迁移到已核实的正式名称，逐文件备份并保护用户数据。
param(
    # 游戏安装目录：迁移只发生在该目录的mods子目录。
    [string]$GameDirectory = 'E:\SteamLibrary\steamapps\common\Hatsune Miku Project DIVA Mega Mix Plus'
)
$ErrorActionPreference = 'Stop'
$project = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$game = (Resolve-Path -LiteralPath $GameDirectory).Path
$mods = [IO.Path]::GetFullPath((Join-Path $game 'mods'))
$legacy = [IO.Path]::GetFullPath((Join-Path $mods 'MMFreeLyrics'))
$target = [IO.Path]::GetFullPath((Join-Path $mods 'DivaKaraoke'))
foreach ($path in @($legacy, $target)) {
    if (-not $path.StartsWith($mods + '\', [StringComparison]::OrdinalIgnoreCase)) { throw '模块迁移目标越界。' }
}
if (Get-Process -Name DivaMegaMix -ErrorAction SilentlyContinue) { throw '游戏仍在运行，未迁移。' }
if (Get-Process -Name DivaModManager -ErrorAction SilentlyContinue) { throw '请先正常关闭Mod管理器，避免其写回旧加载列表。' }
if (Test-Path -LiteralPath $target) { throw '目标DivaKaraoke已存在，未合并或覆盖。' }
if (-not (Test-Path -LiteralPath $legacy)) { throw '未找到旧MMFreeLyrics安装。' }
$dll = Join-Path $project 'artifacts\obs-filter-build\karaoke\DivaKaraoke.dll'
$pdb = Join-Path $project 'artifacts\obs-filter-build\karaoke\DivaKaraoke.pdb'
foreach ($file in @($dll, $pdb)) { if (-not (Test-Path -LiteralPath $file)) { throw '缺少正式名称构建产物。' } }
$backup = Join-Path $project ('artifacts\deployment-backups\karaoke-rename-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
if (-not $backup.StartsWith((Join-Path $project 'artifacts') + '\', [StringComparison]::OrdinalIgnoreCase)) { throw '备份目录越界。' }
if (Test-Path -LiteralPath $backup) { throw '备份目录已存在，未覆盖。' }
$files = @(Get-ChildItem -LiteralPath $legacy -Recurse -File)
if (Get-ChildItem -LiteralPath $legacy -Recurse -Attributes ReparsePoint) { throw '旧安装包含重解析点，未递归迁移。' }
$expected = @{}
foreach ($file in $files) {
    $relative = $file.FullName.Substring($legacy.Length + 1)
    $expected[$relative] = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash
}
[void](New-Item -ItemType Directory -Force $backup)
Copy-Item -LiteralPath $legacy -Destination (Join-Path $backup 'MMFreeLyrics') -Recurse
foreach ($relative in $expected.Keys) {
    if ((Get-FileHash -LiteralPath (Join-Path (Join-Path $backup 'MMFreeLyrics') $relative) -Algorithm SHA256).Hash -ne $expected[$relative]) { throw '完整备份SHA核验失败。' }
}
$loader = Join-Path $game 'config.toml'
$manager = Join-Path $game 'DivaModManager\Config.json'
$loaderText = [IO.File]::ReadAllText($loader)
$loaderUpdated = $loaderText.Replace('"MMFreeLyrics"', '"DivaKaraoke"')
if ($loaderUpdated.Contains('priority') -and -not $loaderUpdated.Contains('"DivaKaraoke"')) { throw '加载列表未登记卡拉OK，未迁移。' }
Copy-Item -LiteralPath $loader -Destination (Join-Path $backup '游戏加载器config.toml')
$managerText = $null
if (Test-Path -LiteralPath $manager) {
    $managerText = [IO.File]::ReadAllText($manager)
    $managerUpdated = $managerText.Replace('"MMFreeLyrics"', '"DivaKaraoke"')
    [void]($managerUpdated | ConvertFrom-Json)
    Copy-Item -LiteralPath $manager -Destination (Join-Path $backup '管理器Config.json')
}
# 已核对源与目标绝对路径在指定mods内；整体改名不重建或丢弃字体、歌词和配置。
Move-Item -LiteralPath $legacy -Destination $target
$utf8 = [Text.UTF8Encoding]::new($false)
foreach ($name in @('config.toml', 'freelyrics.toml')) {
    $path = Join-Path $target $name
    if (-not (Test-Path -LiteralPath $path)) { continue }
    $text = [IO.File]::ReadAllText($path)
    # 只变更正式名称和字体等绝对路径中的目录名，其它选项逐字保持。
    $updated = $text.Replace('MMFreeLyrics', 'DivaKaraoke')
    if ($name -eq 'config.toml') { $updated = [regex]::Replace($updated, '(?m)^name\s*=\s*"[^"]*"', 'name = "DivaKaraoke"') }
    [IO.File]::WriteAllText($path, $updated, $utf8)
    $expected[$name] = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash
}
Copy-Item -LiteralPath $dll -Destination (Join-Path $target 'DivaKaraoke.dll')
Copy-Item -LiteralPath $pdb -Destination (Join-Path $target 'DivaKaraoke.pdb')
foreach ($name in @('MMFreeLyrics.dll', 'MMFreeLyrics.pdb')) {
    $path = Join-Path $target $name
    if (Test-Path -LiteralPath $path) {
        [void](New-Item -ItemType Directory -Force (Join-Path $backup '已退役主文件'))
        Move-Item -LiteralPath $path -Destination (Join-Path (Join-Path $backup '已退役主文件') $name)
    }
    $expected.Remove($name)
}
$expected['DivaKaraoke.dll'] = (Get-FileHash -LiteralPath $dll -Algorithm SHA256).Hash
$expected['DivaKaraoke.pdb'] = (Get-FileHash -LiteralPath $pdb -Algorithm SHA256).Hash
[IO.File]::WriteAllText($loader, $loaderUpdated, $utf8)
if ($null -ne $managerText) { [IO.File]::WriteAllText($manager, $managerUpdated, $utf8) }
foreach ($relative in $expected.Keys) {
    if ((Get-FileHash -LiteralPath (Join-Path $target $relative) -Algorithm SHA256).Hash -ne $expected[$relative]) { throw '迁移后文件SHA不符。' }
}
if (@(Get-ChildItem -LiteralPath $target -Recurse -File).Count -ne $expected.Count) { throw '迁移前后文件数量不符。' }
if ([IO.File]::ReadAllText($loader) -ne $loaderUpdated) { throw '加载列表未正确保存。' }
if ($null -ne $managerText -and [IO.File]::ReadAllText($manager) -ne $managerUpdated) { throw '管理器列表未正确保存。' }
$record = [ordered]@{ status='迁移及逐文件SHA验证通过'; name='DivaKaraoke'; backup=$backup; old=$legacy; target=$target; files=$expected; changed_configs=@('config.toml','freelyrics.toml'); in_game='IN-GAME VERIFICATION REQUIRED' }
$report = Join-Path $project 'artifacts\karaoke-name-restore'
[void](New-Item -ItemType Directory -Force $report)
[IO.File]::WriteAllText((Join-Path $report 'migration.json'),($record|ConvertTo-Json -Depth 5),$utf8)
Write-Output "已恢复DivaKaraoke正式名称：$($expected.Count)份文件逐一核验，歌词与字体保持。"
Write-Output "完整备份：$backup"
