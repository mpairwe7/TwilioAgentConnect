#!/usr/bin/env bash
set -euo pipefail
set -m

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_PY="${ROOT_DIR}/backend/.venv/bin/uvicorn"

if ! command -v curl >/dev/null 2>&1; then
  echo "Missing required tool: curl" >&2
  exit 1
fi

if ! command -v pnpm >/dev/null 2>&1; then
  echo "Missing required tool: pnpm" >&2
  exit 1
fi

if [[ ! -x "${BACKEND_PY}" ]]; then
  echo "Missing backend virtualenv at backend/.venv. Run: cd backend && uv sync" >&2
  exit 1
fi

if [[ ! -d "${ROOT_DIR}/frontend/node_modules" ]]; then
  echo "Missing frontend dependencies. Run: cd frontend && pnpm install" >&2
  exit 1
fi

if [[ ! -f "${ROOT_DIR}/backend/.env" && ! -f "${ROOT_DIR}/.env" && -f "${ROOT_DIR}/backend/.env.example" ]]; then
  install -m 600 "${ROOT_DIR}/backend/.env.example" "${ROOT_DIR}/backend/.env"
  echo "Created backend/.env from backend/.env.example (mode 0600)."
fi

if [[ ! -f "${ROOT_DIR}/frontend/.env.local" && -f "${ROOT_DIR}/frontend/.env.example" ]]; then
  install -m 600 "${ROOT_DIR}/frontend/.env.example" "${ROOT_DIR}/frontend/.env.local"
  echo "Created frontend/.env.local from frontend/.env.example (mode 0600)."
fi

BACKEND_PID=""
FRONTEND_PID=""

cleanup() {
  local exit_code=$?
  trap - INT TERM EXIT
  if [[ -n "${FRONTEND_PID}" ]] && kill -0 "${FRONTEND_PID}" 2>/dev/null; then
    kill -- "-${FRONTEND_PID}" 2>/dev/null || kill "${FRONTEND_PID}" 2>/dev/null || true
  fi
  if [[ -n "${BACKEND_PID}" ]] && kill -0 "${BACKEND_PID}" 2>/dev/null; then
    kill -- "-${BACKEND_PID}" 2>/dev/null || kill "${BACKEND_PID}" 2>/dev/null || true
  fi
  wait 2>/dev/null || true
  exit "${exit_code}"
}
trap cleanup INT TERM EXIT

(
  cd "${ROOT_DIR}/backend"
  exec "${BACKEND_PY}" voice_agent.main:create_app --factory --host 127.0.0.1 --port 8000
) &
BACKEND_PID=$!

READY=0
DEADLINE=$((SECONDS + 20))
while (( SECONDS < DEADLINE )); do
  if ! kill -0 "${BACKEND_PID}" 2>/dev/null; then
    echo "Backend process exited before becoming ready (port 8000 may already be in use)." >&2
    exit 1
  fi
  if curl -fsS --noproxy 127.0.0.1 --max-time 2 http://127.0.0.1:8000/health/ready >/dev/null 2>&1; then
    READY=1
    break
  fi
  sleep 0.5
done

if [[ "${READY}" -ne 1 ]]; then
  echo "Backend did not become ready at http://127.0.0.1:8000/health/ready within 20s." >&2
  exit 1
fi

EFFECTIVE_OPERATOR_API_KEY="$(cd "${ROOT_DIR}/backend" && "${ROOT_DIR}/backend/.venv/bin/python" -c 'from voice_agent.config import Settings; print(Settings().operator_api_key, end="")')"

(
  cd "${ROOT_DIR}/frontend"
  if [[ -n "${EFFECTIVE_OPERATOR_API_KEY}" ]]; then
    export OPERATOR_API_KEY="${EFFECTIVE_OPERATOR_API_KEY}"
  fi
  exec pnpm dev --hostname 127.0.0.1
) &
FRONTEND_PID=$!

cat <<'EOF'

Aegis Voice Devpost Judge Demo is starting (zero API keys required):
  Backend API & WS : http://127.0.0.1:8000  (health: /health/ready)
  Operations UI    : http://127.0.0.1:3000

Suggested 60-second walkthrough:
  1. Open Call Simulator -> click "Run Live Judge Demo"
  2. Optional (Chrome/Edge): click "Restart Call", enter PIN 4821, then toggle "Speak Responses" + "Voice Mic" (headphones recommended)
  3. Open Live Operations -> click "Inspect TwiML" and Context Inspector -> "Intelligence"
  4. Open Handoff Queue -> claim the $4,200 conference handoff
  5. Open Eval Lab -> click "Run Full Eval Suite"

Press Ctrl+C to stop both services.
EOF

while kill -0 "${BACKEND_PID}" 2>/dev/null && kill -0 "${FRONTEND_PID}" 2>/dev/null; do
  sleep 1
done

echo "One of the demo services exited unexpectedly." >&2
exit 1
