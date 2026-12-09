#!/usr/bin/env bash
# Run mock tools (8081) and the agent (8000) without Docker, using .venv and .env.
set -euo pipefail
cd "$(dirname "$0")"
set -a; [ -f .env ] && source .env; set +a
export MOCK_TOOLS_URL=${MOCK_TOOLS_URL:-http://localhost:8081}
(cd mock-tools && ../.venv/bin/uvicorn app:app --port 8081 --log-level warning) &
TOOLS=$!
trap 'kill $TOOLS' EXIT
cd agent && ../.venv/bin/uvicorn app.main:app --port 8000
