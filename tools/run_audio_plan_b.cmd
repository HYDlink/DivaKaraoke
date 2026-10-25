@echo off
chcp 65001 >nul
cd /d "%~dp0.."
echo 方案B：独立GPU音频逐字候选，支持断点续跑。
echo 默认先跑Dear等典型曲；加 --all 跑全部309首。
echo 日志：artifacts\audio-plan-b\progress.log
echo 覆盖：artifacts\audio-plan-b\coverage.md
"artifacts\audio-character-timing\gpu-venv\Scripts\python.exe" "scripts\run_audio_plan_b.py" %*
echo.
echo 本次命令结束。候选需要人工验收，未覆盖现有口型方案。
pause
