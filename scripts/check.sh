#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT/backend"

echo "== ruff format =="
ruff format --check src tests

echo "== ruff lint =="
ruff check src tests

echo "== mypy =="
python -m mypy

echo "== import-linter =="
lint-imports --config .importlinter

echo "== bandit high severity only =="
python -m bandit -r src -lll

echo "== pytest fast subset, path-scoped unit + architecture =="
python -m pytest tests/unit tests/architecture -q --cov=pyrb --cov-report=term-missing

echo
echo "== NOT RUN locally =="
echo "integration, db, concurrency, security, perf, e2e, frontend,"
echo "openapi-drift, alembic-dry-run, pip-audit"
echo
echo "Path scope selects the SAME tests as -m 'unit or architecture' because"
echo "conftest assigns those markers by directory. It does not import integration"
echo "modules, so the fast subset runs even when their dependencies are absent."
