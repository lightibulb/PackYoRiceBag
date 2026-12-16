#!/usr/bin/env bash
# Local gate chain matching CI's EXACT perimeter.
#
# Three harness defects this replaces:
#   * /tmp does not exist on Termux -> logs go to repo-local .gate-logs/
#   * a missing/empty mypy log is a FAILURE, never an "argon2-only" pass
#   * lint scope is `src tests` from backend/ (what CI runs). Widening it to
#     scripts/ surfaces pre-existing operator-script findings that CI does not
#     enforce, which is a scope error, not a product defect.
#
# Structural checks never import an api package: that chain pulls iam.api ->
# auth_service -> argon2, which is absent locally.
set -uo pipefail
D="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ -f "$D/backend/pyproject.toml" ]; then R="$D"
elif [ -f "$D/../backend/pyproject.toml" ]; then R="$(cd "$D/.." && pwd)"
else echo "ABORT: repo root not found." >&2; exit 1; fi
cd "$R"; B="$R/backend"; LOG="$R/.gate-logs"; mkdir -p "$LOG"
FAILED=(); NOT_RUN=()

echo "== compileall =="
(cd "$B" && python3 -m compileall -q src/pyrb tests) || FAILED+=("compileall")

cd "$B"
RUFF=""
if command -v ruff >/dev/null 2>&1; then RUFF="ruff"
elif python3 -c "import ruff" >/dev/null 2>&1; then RUFF="python3 -m ruff"; fi
echo; echo "== ruff (CI scope: src tests) =="
if [ -n "$RUFF" ]; then
  $RUFF format src tests || FAILED+=("ruff-format-write")
  $RUFF check --fix src tests || true
  if $RUFF format --check src tests && $RUFF check src tests; then echo "ruff OK"
  else FAILED+=("ruff"); fi
else NOT_RUN+=("ruff"); fi

echo; echo "== mypy =="
if python3 -c "import mypy" >/dev/null 2>&1; then
  if python3 -m mypy > "$LOG/mypy.txt" 2>&1; then cat "$LOG/mypy.txt"; echo "mypy OK"
  elif [ ! -s "$LOG/mypy.txt" ]; then echo "mypy produced no output"; FAILED+=("mypy-no-output")
  elif grep -E "error:" "$LOG/mypy.txt" \
      | grep -vE "argon2|iam/application/auth_service\.py" | grep -q .; then
    cat "$LOG/mypy.txt"; FAILED+=("mypy")
  else echo "mypy: only the documented argon2-absence cascade"; fi
else NOT_RUN+=("mypy"); fi

echo; echo "== import-linter =="
if command -v lint-imports >/dev/null 2>&1; then
  lint-imports .importlinter || FAILED+=("import-linter")
else NOT_RUN+=("import-linter"); fi

echo; echo "== bandit (high severity) =="
if python3 -c "import bandit" >/dev/null 2>&1; then
  python3 -m bandit -r src -lll -q || FAILED+=("bandit")
else NOT_RUN+=("bandit"); fi

echo; echo "== pytest unit + architecture =="
if python3 -c "import pytest" >/dev/null 2>&1; then
  python3 -m pytest tests/unit tests/architecture -q || FAILED+=("pytest-fast")
else NOT_RUN+=("pytest"); fi

echo; echo "== DB gates =="
if [ -n "${PYRB_TEST_DATABASE__URL:-}" ] && python3 -c "import psycopg" >/dev/null 2>&1; then
  PYRB_DATABASE__URL="${PYRB_DATABASE__URL:-$PYRB_TEST_DATABASE__URL}" \
    python3 -m alembic upgrade head || FAILED+=("alembic")
  python3 -m pytest -m integration -q || FAILED+=("integration")
  python3 -m pytest -m concurrency -q || FAILED+=("concurrency")
else
  NOT_RUN+=("DB gates (PYRB_TEST_DATABASE__URL unset or psycopg missing) — CI authoritative")
fi

cd "$R"
echo; echo "== SUMMARY =="
if [ "${#NOT_RUN[@]}" -gt 0 ]; then
  echo "NOT RUN:"; for i in "${NOT_RUN[@]}"; do echo "  - $i"; done; fi
if [ "${#FAILED[@]}" -gt 0 ]; then
  echo "FAILED:"; for i in "${FAILED[@]}"; do echo "  - $i"; done; exit 1; fi
echo "All executed gates OK. Nothing is verified unless printed above."
