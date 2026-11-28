#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "SIGNAL Linux setup"

if ! command -v python3 &>/dev/null; then
    echo "Python 3 is required. Install it via your package manager."
    exit 1
fi

if [ ! -d ".venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv .venv
fi

source .venv/bin/activate

echo "Installing dependencies..."
pip install --disable-pip-version-check -r requirements.txt
pip install --disable-pip-version-check -r requirements-linux-dev.txt

echo "SIGNAL is ready. Run: ./launch.sh"