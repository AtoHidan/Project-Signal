#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [ ! -d ".venv" ]; then
    echo "Virtual environment not found. Run ./setup.sh first."
    exit 1
fi

source .venv/bin/activate

if [ "${1:-}" = "--smoke-test" ]; then
    export QT_QPA_PLATFORM=offscreen
    python launch.py --smoke-test "${2:-/tmp/signal-smoke}"
else
    python launch.py
fi