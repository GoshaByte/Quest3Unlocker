#!/bin/sh
# QuestUnlocker Linux/macOS source-mode launcher.
# Creates a local virtual environment with the pinned deps, stages both engines and
# runs the unified tool. All arguments are passed through (e.g. --check, --setup,
# --status, --fix-recovery, --restore <manifest>).
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$SCRIPT_DIR"

find_python() {
    for cand in python3.14 python3.13 python3.12 python3.11 python3.10 python3 python; do
        if command -v "$cand" >/dev/null 2>&1; then
            if "$cand" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1; then
                command -v "$cand"
                return 0
            fi
        fi
    done
    return 1
}

if ! PY=$(find_python); then
    echo "[!] Python 3.10+ not found. Install Python 3 and re-run (e.g. sudo apt install python3 python3-venv python3-pip)." >&2
    exit 1
fi

VENV="${QUESTUNLOCKER_VENV:-$SCRIPT_DIR/.venv}"
if [ ! -x "$VENV/bin/python" ]; then
    echo "[*] Creating virtual environment: $VENV"
    "$PY" -m venv "$VENV"
fi
VPY="$VENV/bin/python"

if ! "$VPY" -c "import unicorn, lief, lz4, cryptography, elftools" >/dev/null 2>&1; then
    echo "[*] Installing Python dependencies from requirements-build.txt..."
    "$VPY" -m pip install --upgrade pip >/dev/null
    "$VPY" -m pip install -r "$SCRIPT_DIR/requirements-build.txt"
fi

need_stage=0
if [ ! -f "$SCRIPT_DIR/build/unified/main.py" ]; then
    need_stage=1
else
    for dep in "$SCRIPT_DIR/build.py" "$SCRIPT_DIR/sources/Quest3Unlocker-source.zip" "$SCRIPT_DIR/sources/Quest2Unlocker-source.zip" "$SCRIPT_DIR/src/main.py" "$SCRIPT_DIR/src/common.py" "$SCRIPT_DIR/src/selftest.py"; do
        if [ "$dep" -nt "$SCRIPT_DIR/build/unified/main.py" ]; then
            need_stage=1
        fi
    done
fi
if [ "$need_stage" -eq 1 ]; then
    echo "[*] Staging engines..."
    "$VPY" "$SCRIPT_DIR/build.py" --stage-only
fi

exec "$VPY" "$SCRIPT_DIR/build/unified/main.py" "$@"
