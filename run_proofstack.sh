#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

VENV=".venv"
VENV_PY="$VENV/bin/python"
PORT="${PORT:-8550}"

# Create the environment only if it does not exist yet (Python 3.10 - 3.12).
if [ ! -x "$VENV_PY" ]; then
  PYTHON_BIN=""
  for candidate in "${PYTHON:-}" python3.12 /usr/bin/python3.12 python3.11 python3.10 python3; do
    if [ -n "$candidate" ] && "$candidate" -c 'import sys; assert (3,10) <= sys.version_info[:2] < (3,13)' >/dev/null 2>&1; then
      PYTHON_BIN="$candidate"
      break
    fi
  done
  if [ -z "$PYTHON_BIN" ]; then
    echo "ProofStack requires Python 3.10, 3.11, or 3.12. Install Python 3.12 and retry."
    exit 2
  fi
  echo "Creating isolated environment at $VENV ..."
  "$PYTHON_BIN" -m venv "$VENV"
fi

# pip skips packages that already match, and fixes versions that do not.
echo "Checking dependencies..."
"$VENV_PY" -m pip install -q -r requirements.txt

if ! "$VENV_PY" -m pytest -q; then
  echo "The project tests failed. Fix reported test errors before launching."
  exit 3
fi

echo "Starting ProofStack on port $PORT (Codespaces: open it from the Ports tab)..."
exec "$VENV/bin/flet" run --web --port "$PORT" app/main.py
