#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [ ! -d ".venv" ]; then
    echo "Virtual environment not found. Run ./setup.sh first."
    exit 1
fi

source .venv/bin/activate

# Auto-reconcile dependencies if requirements changed
REQUIREMENTS_HASH_FILE=".venv/.requirements_hash"
CURRENT_HASH=$(sha256sum requirements.txt requirements-linux-dev.txt 2>/dev/null | sha256sum | awk '{print $1}')
STORED_HASH=""
if [ -f "$REQUIREMENTS_HASH_FILE" ]; then
    STORED_HASH=$(cat "$REQUIREMENTS_HASH_FILE")
fi

if [ "$CURRENT_HASH" != "$STORED_HASH" ]; then
    echo "Dependencies changed. Reconciling..."
    pip install --disable-pip-version-check -r requirements.txt
    pip install --disable-pip-version-check -r requirements-linux-dev.txt
    echo "$CURRENT_HASH" > "$REQUIREMENTS_HASH_FILE"
    echo "Dependencies updated."
fi

if [ "${1:-}" = "--smoke-test" ]; then
    export QT_QPA_PLATFORM=offscreen
    python launch.py --smoke-test "${2:-/tmp/signal-smoke}"
else
    python launch.py
fi