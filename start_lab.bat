@echo off
cd /d "%~dp0"
set OPENDOOR_UNLOCKED=1
echo OpenDoor Lab: http://127.0.0.1:8000/chat
python -m uvicorn backend_api:app --host 127.0.0.1 --port 8000
pause
