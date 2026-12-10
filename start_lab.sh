#!/usr/bin/env bash
# Local chat lab: Unlocked mode enabled, reachable from this machine only.
cd "$(dirname "$0")"
export OPENDOOR_UNLOCKED=1
echo "OpenDoor Lab: http://127.0.0.1:8000/chat"
python3 -m uvicorn backend_api:app --host 127.0.0.1 --port 8000
