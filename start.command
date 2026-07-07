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

# 3. Load your API key from the .env file if you made one (see .env.example).
if [ -f .env ]; then
  export $(grep -v '^#' .env | grep -v '^$' | xargs)
fi

# 4. Open the browser once the server has had a second to start.
( sleep 2 && open "http://localhost:8000" ) &

# 5. Start the app. This line keeps running — that's normal.
echo "Starting… your browser will open at http://localhost:8000"
echo "Leave this window open while you use the app. Close it to stop."
uvicorn main:app --host 127.0.0.1 --port 8000
