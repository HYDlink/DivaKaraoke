@echo off
chcp 65001 >nul
setlocal
set "TIMING_ROOT=%~dp0.."
set "TIMING_OUTPUT=%TIMING_ROOT%\artifacts\exported-lyrics"
if not exist "%TIMING_OUTPUT%\cache\export-manifest.json" set "TIMING_OUTPUT=%TIMING_ROOT%\artifacts\v3-library\export"
set "TIMING_INSTALL=%TIMING_ROOT%\lyrics"
if not exist "%TIMING_ROOT%\MMFreeLyrics.dll" set "TIMING_INSTALL=E:\SteamLibrary\steamapps\common\Hatsune Miku Project DIVA Mega Mix Plus\mods\MMFreeLyrics\lyrics"
if not exist "%TIMING_OUTPUT%\cache\export-manifest.json" goto missing
if not "%~1"=="" goto custom
rem 复用全部成功缓存重建时间旁路，保留行级歌词与歌手归属。
python "%TIMING_ROOT%\scripts\export_lyrics.py" --output-dir "%TIMING_OUTPUT%" --rebuild-timing-only --timing-all --allow-mouth-proxy --allow-group-proxy --install-dir "%TIMING_INSTALL%"
goto done
:custom
python "%TIMING_ROOT%\scripts\export_lyrics.py" %*
goto done
:missing
echo 未找到成功导出缓存，请先运行歌词导出入口。
set "TIMING_RESULT=2"
goto finish
:done
set "TIMING_RESULT=%errorlevel%"
if not "%TIMING_RESULT%"=="0" echo 逐字重建失败，旧成功缓存与用户文件保留。
:finish
echo 操作结束，按任意键关闭窗口。
pause >nul
exit /b %TIMING_RESULT%
