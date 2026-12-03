#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACK="$ROOT/backend"
cd "$BACK"

python -m piptools compile pyproject.toml --extra dev --output-file requirements.lock --no-header --quiet

echo "Wrote backend/requirements.lock"
echo "Review the lock file, then commit it if reproducible installation is desired."

