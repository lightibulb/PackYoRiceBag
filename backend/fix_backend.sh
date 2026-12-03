#!/usr/bin/env bash
# fix_backend.sh - applies the fixes found in the PackYoRiceBag backend review.
#
# Usage (from anywhere):
#   bash fix_backend.sh                    # run from inside backend/, apply the fixes
#   bash fix_backend.sh /path/to/backend   # or name the folder
#   add --install (anywhere) to also rebuild .venv and run checks
#
# Safe to run twice. Every file it changes is first copied to <file>.bak-fix.

set -euo pipefail

BACKEND="."
INSTALL="no"
for arg in "$@"; do
  case "$arg" in
    --install|-i) INSTALL="yes" ;;
    -h|--help)    sed -n '2,8p' "$0"; exit 0 ;;
    -*)           echo "Unknown option: $arg (only --install is supported)"; exit 1 ;;
    *)            BACKEND="$arg" ;;
  esac
done

cd -- "$BACKEND"
if ! grep -q '^name = "pyrb"' pyproject.toml 2>/dev/null; then
  echo "ERROR: $(pwd) does not look like the pyrb backend folder (no pyproject.toml with name = \"pyrb\")."
  exit 1
fi
echo "Fixing: $(pwd)"
echo

python3 - <<'PY'
import re
import shutil
from pathlib import Path


def backup(path: Path) -> None:
    dest = path.with_name(path.name + ".bak-fix")
    if not dest.exists():
        shutil.copy2(path, dest)


def edit(path: str, label: str, fn) -> None:
    p = Path(path)
    old = p.read_text(encoding="utf-8")
    new = fn(old)
    if new == old:
        print(f"  - already fine : {label}")
        return
    backup(p)
    p.write_text(new, encoding="utf-8")
    print(f"  + fixed        : {label}")


# 1. pytest-asyncio setting with no pytest-asyncio -> pytest refuses to start (--strict-config)
edit(
    "pyproject.toml",
    "removed asyncio_default_fixture_loop_scope from pyproject.toml",
    lambda s: re.sub(r'^asyncio_default_fixture_loop_scope\s*=.*\n\n?', "", s, flags=re.M),
)

# 2. Test that can never fail: unknown keys are only rejected from a .env FILE, not os.environ
OLD_TEST = '''def test_unknown_env_key_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PYRB_DATABASE__URL", VALID_URL)
    monkeypatch.setenv("PYRB_NOT_A_FIELD", "1")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
'''
NEW_TEST = '''def test_unknown_env_key_is_rejected(tmp_path: Path) -> None:
    # pydantic-settings forbids unknown keys from a .env FILE (not from os.environ).
    env_file = tmp_path / ".env"
    env_file.write_text(f"PYRB_DATABASE__URL={VALID_URL}\\nPYRB_NOT_A_FIELD=1\\n", encoding="utf-8")
    with pytest.raises(ValidationError):
        Settings(_env_file=env_file)
'''


def fix_config_test(s: str) -> str:
    if OLD_TEST not in s:
        return s
    s = s.replace(OLD_TEST, NEW_TEST)
    if "from pathlib import Path" not in s:
        s = s.replace("import pytest\n", "from pathlib import Path\n\nimport pytest\n", 1)
    return s


edit("tests/unit/test_config.py", "rewrote test_unknown_env_key_is_rejected", fix_config_test)

# 3. Ruff E501 (lines over 100 chars)
OLD_INIT = (
    "    def __init__(self, detail: str | None = None, *, "
    "errors: list[dict[str, Any]] | None = None) -> None:\n"
)
NEW_INIT = (
    "    def __init__(\n"
    "        self,\n"
    "        detail: str | None = None,\n"
    "        *,\n"
    "        errors: list[dict[str, Any]] | None = None,\n"
    "    ) -> None:\n"
)
edit(
    "src/pyrb/platform/errors.py",
    "split long line in platform/errors.py",
    lambda s: s.replace(OLD_INIT, NEW_INIT),
)

OLD_DETAIL = (
    '        detail = exc.detail if isinstance(exc.detail, str) '
    'and exc.status_code < 500 else "Request failed."\n'
)
NEW_DETAIL = (
    "        client_safe = isinstance(exc.detail, str) and exc.status_code < 500\n"
    '        detail = exc.detail if client_safe else "Request failed."\n'
)
edit(
    "src/pyrb/platform/web/errors.py",
    "split long line in platform/web/errors.py",
    lambda s: s.replace(OLD_DETAIL, NEW_DETAIL),
)


# 4. Duplicate PYRB_DATABASE__URL in .env: keep only the LAST one (the one that already wins)
def dedupe_env(s: str) -> str:
    lines = s.splitlines(keepends=True)
    idx = [i for i, ln in enumerate(lines) if ln.startswith("PYRB_DATABASE__URL=")]
    if len(idx) < 2:
        return s
    drop = set(idx[:-1])
    kept = [ln for i, ln in enumerate(lines) if i not in drop]
    return "".join(kept)


if Path(".env").exists():
    edit(".env", "removed duplicate PYRB_DATABASE__URL (kept the last one)", dedupe_env)
else:
    print("  - skipped      : no .env file here")
PY

echo
echo "Checking the result..."
python3 -m compileall -q src tests alembic >/dev/null && echo "  + all Python files compile"
LONG=$(awk 'length>100 {print FILENAME":"FNR}' $(find src tests alembic -name '*.py') || true)
if [[ -z "$LONG" ]]; then echo "  + no lines over 100 chars"; else echo "  ! still too long: $LONG"; fi

if [[ "$INSTALL" == "yes" ]]; then
  echo
  echo "Rebuilding .venv and installing dependencies..."
  PY=""
  for c in python3.14 python3.13 python3.12 python3; do
    command -v "$c" >/dev/null 2>&1 && PY="$c" && break
  done
  rm -rf .venv
  "$PY" -m venv .venv
  # shellcheck disable=SC1091
  source .venv/bin/activate
  python -m pip install -q --upgrade pip
  python -m pip install -q -e ".[dev]"
  echo
  echo "Running ruff..."
  ruff check . || true
  echo
  echo "Running tests that don't need a database..."
  pytest -m "not db"
fi

cat <<'EOF'

Done. Next steps:
  1. If you did not use --install:
       python -m venv .venv && source .venv/bin/activate
       pip install -e ".[dev]"
       pytest -m "not db"
  2. For the database tests, create a separate database (pyrb_test), then in your shell:
       export PYRB_TEST_DATABASE__URL='postgresql+psycopg://pyrb:YOURPASSWORD@127.0.0.1:5432/pyrb_test'
       pytest
     (Do NOT put that line in .env.)  Note: one test requires PostgreSQL major version 17.
EOF
