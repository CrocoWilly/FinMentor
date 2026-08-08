#!/usr/bin/env bash
# Resume work: bring up Docker, the database, and the dev servers.
# Idempotent — anything already running is left alone. Servers run detached (nohup); their
# logs go to .dev/ (gitignored). Pause again with scripts/dev-down.sh.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEV="$ROOT/.dev"
mkdir -p "$DEV"

# 1. Docker daemon ---------------------------------------------------------
if ! docker info >/dev/null 2>&1; then
  echo "==> Starting Docker Desktop (first boot can take ~30s)..."
  open -a Docker
  for _ in $(seq 1 60); do
    docker info >/dev/null 2>&1 && break
    sleep 2
  done
  docker info >/dev/null 2>&1 || { echo "✗ Docker did not start — open Docker Desktop manually"; exit 1; }
fi
echo "✓ Docker running"

# 2. Postgres --------------------------------------------------------------
echo "==> Starting database..."
docker compose -f "$ROOT/docker-compose.yml" up -d >/dev/null
for _ in $(seq 1 30); do
  [ "$(docker inspect --format '{{.State.Health.Status}}' finmentor-db 2>/dev/null)" = "healthy" ] && break
  sleep 2
done
echo "✓ database healthy"

# 3. Backend ---------------------------------------------------------------
if lsof -ti :8000 >/dev/null 2>&1; then
  echo "· backend already running (port 8000)"
else
  echo "==> Starting backend..."
  ( cd "$ROOT/backend" && nohup uv run uvicorn app.main:app --port 8000 --log-level info \
      >"$DEV/backend.log" 2>&1 & echo $! >"$DEV/backend.pid" )
  echo "✓ backend starting (log: .dev/backend.log)"
fi

# 4. Frontend --------------------------------------------------------------
if lsof -ti :3000 >/dev/null 2>&1; then
  echo "· frontend already running (port 3000)"
else
  echo "==> Starting frontend..."
  ( cd "$ROOT/frontend" && nohup pnpm dev --port 3000 \
      >"$DEV/frontend.log" 2>&1 & echo $! >"$DEV/frontend.pid" )
  echo "✓ frontend starting (log: .dev/frontend.log)"
fi

echo ""
echo "Backend:  http://localhost:8000   (/docs for interactive API)"
echo "Frontend: http://localhost:3000"
echo "Logs:     tail -f .dev/backend.log .dev/frontend.log"
echo "Pause:    scripts/dev-down.sh"
