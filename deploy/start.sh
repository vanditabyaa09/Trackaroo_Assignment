#!/bin/sh
# Start the mock tools on an internal port, wait until they answer, then run the
# agent in the foreground on the port the host gives us ($PORT).
set -e
cd /srv/mock-tools
PORT=8081 uvicorn app:app --host 127.0.0.1 --port 8081 --log-level warning &
for i in $(seq 1 40); do
  python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8081/health', timeout=1)" 2>/dev/null && break
  sleep 0.5
done
cd /srv/agent
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-10000}" --proxy-headers --forwarded-allow-ips='*'
