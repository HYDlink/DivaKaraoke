@echo off
chcp 65001 >nul
setlocal
set "MILIKARA_ROOT=%~dp0.."
cd /d "%MILIKARA_ROOT%"
set "PYTHONUTF8=1"
if not exist "artifacts\milikara\venv\Scripts\milikara.exe" (
  echo 正在安装独立工作台环境，详细日志保存在本项目。
  python scripts\setup_milikara.py
  if errorlevel 1 goto failed
)
"artifacts\milikara\venv\Scripts\python.exe" scripts\milikara_bridge.py workbench %*
if errorlevel 1 goto failed
echo 原版工作台已打开。首次进入请选详细模式，在项目列表打开对应歌曲。
echo 首次导入自动对齐；已有结果和人工项目会保留。
exit /b 0
:failed
echo 工作台未完成，请查看上方中文说明和 artifacts\milikara 下的日志。
pause
exit /b 1
