#!/usr/bin/env bash
# Start FastAPI backend + Streamlit UI (run from project root)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

PYTHON="${PYTHON:-python3.13}"
if ! command -v "$PYTHON" &>/dev/null; then
  PYTHON=python3
fi

if [[ ! -d .venv ]]; then
  "$PYTHON" -m venv .venv
  .venv/bin/pip install -r requirements.txt
fi

source .venv/bin/activate

if [[ ! -f .env ]]; then
  cp .env.example .env
  echo "Created .env from .env.example — set OLLAMA_BASE_URL to your DGX host."
fi

echo "Starting API on http://127.0.0.1:8001"
uvicorn app.main:app --host 127.0.0.1 --port 8001 --reload &
API_PID=$!

sleep 2
echo "Starting UI on http://127.0.0.1:8501"
streamlit run ui/streamlit_app.py --server.port 8501

kill $API_PID 2>/dev/null || true
