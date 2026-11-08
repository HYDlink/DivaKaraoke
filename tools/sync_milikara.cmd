@echo off
chcp 65001 >nul
setlocal
set "MILIKARA_ROOT=%~dp0.."
cd /d "%MILIKARA_ROOT%"
set "PYTHONUTF8=1"
"artifacts\milikara\venv\Scripts\python.exe" scripts\sync_milikara.py %*
if errorlevel 1 goto failed
echo 同步完成。游戏内 Ctrl+G 的歌词页可选择 MiliKara 候选。
pause
exit /b 0
:failed
echo 同步未完成；已有游戏数据未被当作新结果验收。
pause
exit /b 1
