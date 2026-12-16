#!/usr/bin/env bash
# Start SiteCheck agent resident on this VM.
# Restart:  bash run_agent.sh restart
# Logs:     logs/agent.log   PID: logs/agent.pid
set -u
cd "$(dirname "$0")"
mkdir -p logs
# httpx in this VM chokes on bracketed IPv6 entries in the default no_proxy
export no_proxy="127.0.0.1,localhost"
export NO_PROXY="127.0.0.1,localhost"

if [ -f logs/agent.pid ] && kill -0 "$(cat logs/agent.pid)" 2>/dev/null; then
  if [ "${1:-}" = "restart" ]; then
    kill "$(cat logs/agent.pid)" 2>/dev/null
    sleep 2
  else
    echo "already running (pid $(cat logs/agent.pid))"
    exit 0
  fi
fi

setsid nohup .venv/bin/python agent.py >> logs/agent.log 2>&1 &
echo $! > logs/agent.pid
sleep 6
echo "started pid $(cat logs/agent.pid)"
tail -5 logs/agent.log
