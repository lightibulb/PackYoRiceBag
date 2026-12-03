#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACK="$ROOT/backend"
cd "$BACK"
EXPR="${1:-unit or architecture or (integration and not db)}"
python -m pytest -m "$EXPR" -q
