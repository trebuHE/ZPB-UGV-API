#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SIM_DIR="$ROOT/src/panther-autonomy-pkg"
API_FILE="$ROOT/src/ugv-api/compose.api-sim.yaml"
CLIENT_DIR="$ROOT/src/client"
API_URL="${API_URL:-http://localhost:8000}"
KEEP="${KEEP:-0}"
SIM_PID=""
SIM_STARTED_WITH_SETSID=0
MODE="all"

log() { printf '==> %s\n' "$*"; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

require() {
  command -v "$1" >/dev/null 2>&1 || die "required command not found: $1"
}

usage() {
  cat <<'EOF'
Usage: start-all.sh [--no-client | --client-only]

  (no flag)       Start simulation, API container and GUI client
  --no-client     Start simulation and API container only (foreground)
  --client-only   Start only the GUI client against a running backend
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --no-client)
      [[ "$MODE" == "client" ]] && die "cannot combine --no-client and --client-only"
      MODE="backend"
      ;;
    --client-only)
      [[ "$MODE" == "backend" ]] && die "cannot combine --no-client and --client-only"
      MODE="client"
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      die "unknown argument: $1"
      ;;
  esac
  shift
done

START_SIM=1
START_API=1
START_CLIENT=1
if [[ "$MODE" == "backend" ]]; then
  START_CLIENT=0
elif [[ "$MODE" == "client" ]]; then
  START_SIM=0
  START_API=0
fi

cleanup() {
  status=$?
  trap - EXIT INT TERM

  if [[ "$START_SIM" -eq 0 && "$START_API" -eq 0 ]]; then
    exit "$status"
  fi

  if [[ "$KEEP" == "1" ]]; then
    log "KEEP=1, leaving the API and simulation running."
    exit "$status"
  fi

  log "Stopping API and simulation..."
  docker compose -f "$API_FILE" down --remove-orphans >/dev/null 2>&1 || true

  if [[ -n "$SIM_PID" ]] && kill -0 "$SIM_PID" >/dev/null 2>&1; then
    if [[ "$SIM_STARTED_WITH_SETSID" == "1" ]]; then
      kill -- -"$SIM_PID" >/dev/null 2>&1 || true
    else
      kill "$SIM_PID" >/dev/null 2>&1 || true
    fi
    wait "$SIM_PID" 2>/dev/null || true
  fi

  (cd "$SIM_DIR" && docker compose -f compose.simulation.yaml down) || true
  exit "$status"
}

trap 'exit 130' INT TERM
trap cleanup EXIT

if [[ "$START_SIM" -eq 1 || "$START_API" -eq 1 ]]; then
  require docker
  docker compose version >/dev/null 2>&1 || die "docker compose plugin not available"
fi
if [[ "$START_SIM" -eq 1 ]]; then
  require just
  [[ -f "$SIM_DIR/justfile" ]] || die "missing $SIM_DIR/justfile (is the submodule initialized?)"
fi
if [[ "$START_API" -eq 1 ]]; then
  require curl
  [[ -f "$API_FILE" ]] || die "missing $API_FILE"
fi
if [[ "$START_CLIENT" -eq 1 ]]; then
  require python3
  [[ -f "$CLIENT_DIR/main.py" ]] || die "missing $CLIENT_DIR/main.py"
fi

if [[ "$START_SIM" -eq 1 ]]; then
  log "Starting simulation..."
  if command -v setsid >/dev/null 2>&1; then
    setsid bash -c 'cd "$1" && exec just start-simulation' _ "$SIM_DIR" &
    SIM_STARTED_WITH_SETSID=1
  else
    (cd "$SIM_DIR" && exec just start-simulation) &
  fi
  SIM_PID=$!
fi

if [[ "$START_API" -eq 1 ]]; then
  log "Starting API container..."
  docker compose -f "$API_FILE" up -d api

  log "Waiting for API at $API_URL/health ..."
  api_ready=0
  for _ in $(seq 1 90); do
    if curl -fsS "$API_URL/health" >/dev/null 2>&1; then
      api_ready=1
      break
    fi
    sleep 1
  done
  if [[ "$api_ready" -ne 1 ]]; then
    docker compose -f "$API_FILE" logs --tail=50 api || true
    die "API did not become healthy at $API_URL within 90s"
  fi
  log "API is healthy."
fi

if [[ "$START_CLIENT" -eq 1 ]]; then
  if [[ ! -x "$CLIENT_DIR/.venv/bin/python" ]]; then
    log "Creating client virtual environment..."
    python3 -m venv "$CLIENT_DIR/.venv"
    "$CLIENT_DIR/.venv/bin/pip" install --quiet -r "$CLIENT_DIR/requirements.txt"
  fi

  log "Starting client GUI..."
  (cd "$CLIENT_DIR" && "$CLIENT_DIR/.venv/bin/python" main.py)
elif [[ "$START_SIM" -eq 1 ]]; then
  log "Backend is running (Ctrl+C to stop)..."
  wait "$SIM_PID"
fi
