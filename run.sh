#!/usr/bin/env bash
# run.sh — one-command launcher for photo_bg_tool.py  (v0.0.4)
#
# What this does, and why:
#   Ubuntu 24.04+ blocks "pip install" from touching your system Python at
#   all (PEP 668 "externally managed environment"), even with --user. The
#   only sudo-free way around it is a private, isolated Python environment
#   just for this tool. This script creates that environment automatically
#   the first time you run it (in a hidden ".venv" folder right next to
#   this script), installs the few required packages into it, and then
#   just runs the tool. Every time after that, it detects the environment
#   already exists and skips straight to running your command.
#
#   You never need to "activate" anything, run venv commands yourself, use
#   sudo, or pass --break-system-packages. Just run this script.
#
# Usage (identical to running the Python script directly):
#   ./run.sh input.jpg output.png --passport --dpi 300
#   ./run.sh --check

set -e  # stop immediately if any step below fails, rather than limping on

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_DIR="$SCRIPT_DIR/.venv"

# --- Upfront check: does this system's Python actually have the "venv" ---
# --- module available? Some minimal/server Ubuntu installs ship without ---
# --- it, in which case python3 -m venv fails with a cryptic error.      ---
if [ ! -d "$ENV_DIR" ]; then
    if ! python3 -c "import venv" >/dev/null 2>&1; then
        cat <<'EOF'
This tool needs Python's built-in "venv" module to set up its private,
isolated environment, but it isn't available on this system.

This is the ONE place where a system-level install is genuinely required —
it's a standard, official Ubuntu package (not one of this tool's own
dependencies), and it's a one-time setup step. Run:

    sudo apt install python3-venv

Then run this script again — everything after that stays sudo-free.
EOF
        exit 1
    fi
fi

# Create the private environment only if it doesn't already exist.
if [ ! -d "$ENV_DIR" ]; then
    echo "First-time setup: creating a private environment for this tool..."
    echo "(This happens once. It lives in $ENV_DIR and never touches your system Python.)"

    VENV_ERROR_LOG="$(mktemp)"
    if ! python3 -m venv "$ENV_DIR" 2>"$VENV_ERROR_LOG"; then
        echo ""
        echo "Failed to create the private environment. Details:"
        cat "$VENV_ERROR_LOG"
        rm -f "$VENV_ERROR_LOG"
        echo ""
        echo "If the message above mentions 'ensurepip' or 'pip' being unavailable,"
        echo "the fix is the same one-time system package:"
        echo ""
        echo "    sudo apt install python3-venv"
        echo ""
        exit 1
    fi
    rm -f "$VENV_ERROR_LOG"

    echo "Installing required packages (this may take a minute)..."
    "$ENV_DIR/bin/pip" install --quiet --upgrade pip
    "$ENV_DIR/bin/pip" install --quiet -r "$SCRIPT_DIR/requirements.txt"
    echo "Setup complete."
    echo ""
fi

# Run the actual tool inside the private environment, passing through
# whatever arguments you gave this script.
exec "$ENV_DIR/bin/python" "$SCRIPT_DIR/photo_bg_tool.py" "$@"
