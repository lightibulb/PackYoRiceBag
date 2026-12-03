#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACK="$ROOT/backend"
cd "$BACK"

echo "== ruff format =="
python -m ruff format --check src tests

echo "== ruff lint =="
python -m ruff check src tests

echo "== mypy =="
python -m mypy

echo "== import-linter =="
if command -v lint-imports >/dev/null 2>&1; then
  lint-imports --config .importlinter
else
  python -m importlinter.cli --config .importlinter
fi

echo "== bandit high severity only =="
python -m bandit -r src -lll

echo "== pytest local subset with coverage =="
python -m pytest -m "unit or architecture or (integration and not db)" -q --cov=pyrb --cov-report=term-missing

echo
echo "== NOT RUN locally, require CI or PostgreSQL or other infrastructure =="
echo "db, concurrency, security, perf, e2e, frontend, openapi-drift, alembic-dry-run, pip-audit"
echo "Use scripts/test.sh for targeted marker runs."
