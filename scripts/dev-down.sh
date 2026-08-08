#!/usr/bin/env bash
# Pause work: stop the dev servers and the database container to free resources.
# Data survives in the Docker volume. By default also quits Docker Desktop to reclaim RAM
# (this machine is memory-constrained); pass --keep-docker to leave Docker running.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

KEEP_DOCKER=0
[ "${1:-}" = "--keep-docker" ] && KEEP_DOCKER=1

stop_port() {
  local name="$1" port="$2" pids
  pids="$(lsof -ti ":$port" 2>/dev/null || true)"
  if [ -n "$pids" ]; then
    echo "$pids" | xargs kill 2>/dev/null || true
    echo "✓ stopped $name (port $port)"
  else
    echo "· $name not running (port $port)"
  fi
}

echo "==> Stopping dev servers"
stop_port "backend" 8000
stop_port "frontend" 3000

echo "==> Stopping database container (data preserved in volume)"
if docker compose -f "$ROOT/docker-compose.yml" down >/dev/null 2>&1; then
  echo "✓ container stopped"
else
  echo "· container not running / Docker already off"
fi

if [ "$KEEP_DOCKER" -eq 0 ]; then
  echo "==> Quitting Docker Desktop to free RAM (--keep-docker to skip)"
  if osascript -e 'quit app "Docker Desktop"' >/dev/null 2>&1; then
    echo "✓ Docker Desktop quit"
  else
    echo "· Docker Desktop was not running"
  fi
fi

echo "Done. Resume with scripts/dev-up.sh"
