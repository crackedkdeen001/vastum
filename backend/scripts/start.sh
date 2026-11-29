#!/usr/bin/env bash
# Render start command. Migrations run here rather than as a preDeployCommand
# because pre-deploy is not available on Render's free web-service plan.
set -euo pipefail
cd "$(dirname "$0")/.."
.venv/bin/alembic upgrade head
exec .venv/bin/uvicorn app.main:app \
  --host 0.0.0.0 --port "${PORT:-8000}" \
  --proxy-headers --forwarded-allow-ips="*"
