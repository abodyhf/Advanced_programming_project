#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv
fi
.venv/bin/python -m pip install --disable-pip-version-check -q -r requirements.txt

# An earlier copy of this app may still be running on port 8000 with old code or an old
# catalogue. Stop that copy (only a Python process running app.py) so this one can start.
if command -v lsof >/dev/null 2>&1; then
  for pid in $(lsof -ti tcp:8000 -sTCP:LISTEN 2>/dev/null || true); do
    if ps -o command= -p "$pid" 2>/dev/null | grep -q "python.*app\.py"; then
      echo "Stopping the earlier WatchTogether copy..."
      kill "$pid" 2>/dev/null || true
      sleep 2
    else
      echo "Port 8000 is used by another program: $(ps -o comm= -p "$pid" 2>/dev/null || echo unknown)"
    fi
  done
fi

echo
echo "Open http://127.0.0.1:8000 in your browser. Keep this terminal open."
# Open the browser once the server has had time to start.
if command -v open >/dev/null 2>&1; then
  (sleep 6; open "http://127.0.0.1:8000") >/dev/null 2>&1 &
elif command -v xdg-open >/dev/null 2>&1; then
  (sleep 6; xdg-open "http://127.0.0.1:8000") >/dev/null 2>&1 &
fi
exec .venv/bin/python app.py
