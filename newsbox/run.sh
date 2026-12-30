#!/usr/bin/env bash
# Start the newsbox spectrum-news service (LAN, :8899).
set -euo pipefail
cd "$(dirname "$0")"
[ -f newsbox.pid ] && kill "$(cat newsbox.pid)" 2>/dev/null || true
nohup ../.venv/bin/python server.py >> newsbox.log 2>&1 &
echo $! > newsbox.pid
echo "newsbox started (pid $(cat newsbox.pid)) on :8899, log: newsbox.log"
