#!/bin/bash
# Double-click this file to start the IRR Reading Log.
# It sets everything up the first time, then just launches the app.
# A Terminal window will open and stay open — that window IS the running app.
# To stop the app, close that window (or press Ctrl+C in it).

cd "$(dirname "$0")" || exit 1

# 1. Create the Python environment the first time (uses python3.13).
if [ ! -d .venv ]; then
  echo "First run — setting up (this takes a minute)…"
  python3.13 -m venv .venv || { echo "Could not find python3.13. Install it, then try again."; read; exit 1; }
fi

# 2. Activate it and make sure the libraries are installed.
source .venv/bin/activate
pip install -q -r requirements.txt

# 3. Make sure your Anthropic API key is saved. Ask once on first run.
if ! grep -q '^ANTHROPIC_API_KEY=sk-' .env 2>/dev/null; then
  echo ""
  echo "One-time setup: I need your Anthropic API key so the AI Cross-Check works."
  echo "Get one at https://console.anthropic.com/  (API Keys). It starts with sk-ant-"
  printf "Paste your key here and press Enter: "
  read -r KEY
  if [ -n "$KEY" ]; then
    # Remove any old key line, then save the new one.
    [ -f .env ] && grep -v '^ANTHROPIC_API_KEY=' .env > .env.tmp && mv .env.tmp .env
    echo "ANTHROPIC_API_KEY=$KEY" >> .env
    echo "Saved. You won't be asked again."
  else
    echo "No key entered — the app will still run, but the AI button won't work yet."
  fi
fi

# The app reads .env automatically (via python-dotenv), so nothing to export here.

# 4. Open the browser once the server has had a second to start.
( sleep 2 && open "http://localhost:8000" ) &

# 5. Start the app. This line keeps running — that's normal.
echo "Starting… your browser will open at http://localhost:8000"
echo "Leave this window open while you use the app. Close it to stop."
uvicorn main:app --host 127.0.0.1 --port 8000
