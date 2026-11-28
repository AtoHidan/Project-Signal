#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "SIGNAL Linux setup"

# Detect distribution
if [ -f /etc/os-release ]; then
    . /etc/os-release
    DISTRO="${ID:-unknown}"
else
    DISTRO="unknown"
fi

echo "Detected distribution: $DISTRO"

# Check Python
if ! command -v python3 &>/dev/null; then
    echo "Python 3 is required."
    case "$DISTRO" in
        ubuntu|debian) echo "Install with: sudo apt install python3 python3-venv python3-pip" ;;
        fedora) echo "Install with: sudo dnf install python3 python3-pip" ;;
        arch) echo "Install with: sudo pacman -S python python-pip" ;;
        *) echo "Install Python 3 via your package manager." ;;
    esac
    exit 1
fi

PYTHON_VERSION=$(python3 --version 2>&1 | awk '{print $2}')
echo "Python version: $PYTHON_VERSION"

# Create venv if needed
if [ ! -d ".venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv .venv
fi

source .venv/bin/activate

# Check if requirements changed
REQUIREMENTS_HASH_FILE=".venv/.requirements_hash"
CURRENT_HASH=$(sha256sum requirements.txt requirements-linux-dev.txt 2>/dev/null | sha256sum | awk '{print $1}')
STORED_HASH=""
if [ -f "$REQUIREMENTS_HASH_FILE" ]; then
    STORED_HASH=$(cat "$REQUIREMENTS_HASH_FILE")
fi

if [ "$CURRENT_HASH" != "$STORED_HASH" ]; then
    echo "Installing/updating dependencies..."
    pip install --disable-pip-version-check -r requirements.txt
    pip install --disable-pip-version-check -r requirements-linux-dev.txt
    echo "$CURRENT_HASH" > "$REQUIREMENTS_HASH_FILE"
    echo "Dependencies updated."
else
    echo "Dependencies already up to date."
fi

echo "SIGNAL is ready. Run: ./launch.sh"