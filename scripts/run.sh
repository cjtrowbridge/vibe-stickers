#!/bin/sh
# Run a sticker action from any directory after the host bootstrap succeeds.
# Preserve setup failures and pass cancellation to the Python process.
set -eu
cd "$(dirname "$0")/.."
python3 scripts/bootstrap.py
exec .venv/bin/python -I scripts/stickers.py "$@"
