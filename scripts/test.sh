#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT/backend"

if [ "$#" -eq 0 ]; then
  python -m pytest tests/unit tests/architecture -q
else
  python -m pytest -m "$1" -q
fi
