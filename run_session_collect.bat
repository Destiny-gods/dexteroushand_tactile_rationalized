@echo off
setlocal

cd /d %~dp0

REM 默认参数，可按需修改
set HOST=192.168.11.210
set PORT=6000
set UNIT_ID=1
set HZ=20
set DURATION=60
set TACTILE=none

echo 启动会话采集...
echo host=%HOST% port=%PORT% unit_id=%UNIT_ID% hz=%HZ% duration=%DURATION%

python tools\session_collect.py --host %HOST% --port %PORT% --unit-id %UNIT_ID% --hz %HZ% --duration %DURATION% --tactile %TACTILE%

echo.
echo 采集结束，按任意键退出。
pause >nul

