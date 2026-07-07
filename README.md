# IRR Reading Log

A private, local reading log for my MSc Individual Research Report on whether the
debt-financed AI-infrastructure ecosystem is developing bank-like fragilities.

**The whole point:** for every paper, I write my own analysis on the right, and
Claude writes a *cross-check* on the left. The two are stored, shown, and
exported **completely separately** — exports pull from my notes only, so AI text
can never leak into my submission. (Supervisor's rule: AI as a second opinion,
never in the final work.)

## What it does

- Handles **papers, articles, and books** — paste a DOI, URL, arXiv link, or
  title and admin metadata (authors, year, venue, citation count, abstract)
  auto-fills from OpenAlex / Crossref (or by scraping the page for web articles).
- Each source gets an auto-detected **type** (Paper / Article / Book / Other),
  shown as a badge and editable per source. Filter the log by type at the top.
- Side-by-side view: **AI Cross-Check** (left, read-only) vs **My Notes** (right,
  editable) for six fields: Core Argument, Methodology & Data, Key Findings,
  What They Don't Examine, Relevance to My IRR, Notes for Supervisor.
- "Run AI Cross-Check" asks Claude (Opus 4.8) for a second opinion on every field.
- Export to Markdown — **my notes only**.

## One-time setup

You need Python 3.11+ (`python3.13` is installed on this machine).

```bash
cd ~/irr-reading-log
python3.13 -m venv .venv           # create an isolated Python environment
source .venv/bin/activate          # switch into it
pip install -r requirements.txt    # install the libraries
```

Set your Anthropic API key (needed for the AI cross-check):

```bash
export ANTHROPIC_API_KEY="sk-ant-..."   # get one at console.anthropic.com
```

## Running it — the easy way

**Double-click `start.command`** in Finder.

The first time, it asks for your Anthropic API key (get one at
<https://console.anthropic.com/> under API Keys) and saves it to a local `.env`
file — so it's asked once and never again. Then a Terminal window opens (that
window *is* the running app), your browser opens at <http://localhost:8000>,
and you're in. To stop, close that window.

Your key stays on your machine in `.env` (which git ignores) — it is never
uploaded or committed anywhere.

> First time only: macOS may warn that it's from an unidentified developer.
> Right-click `start.command` → **Open** → **Open** to allow it once.

## Running it — the manual way

```bash
source .venv/bin/activate               # if not already active
export ANTHROPIC_API_KEY="sk-ant-..."   # if not already set this session
uvicorn main:app --reload
```

Then open <http://localhost:8000>. Press Ctrl+C in the terminal to stop.

**Note:** the app only works while it's running in a terminal window. The URL is
not a file — closing the terminal (or restarting your Mac) stops it, and you just
double-click `start.command` again to bring it back.

## The files (all small and editable)

| File | What it is |
|------|-----------|
| `main.py` | The web server and all the pages/routes. |
| `db.py` | The database (a single file, `irr.db`). |
| `api_clients.py` | Fetches paper metadata from OpenAlex / Crossref / web. |
| `ai.py` | Calls Claude for the cross-check. Model is one line at the top. |
| `fields.py` | The list of fields + your research context. Edit here to add fields. |
| `templates/` | The HTML pages. |

## Changing things

- **Swap the AI model:** edit `MODEL = "claude-opus-4-8"` at the top of `ai.py`.
- **Add / rename a field:** edit the `FIELDS` list in `fields.py`, then delete
  `irr.db` so the database is rebuilt with the new columns.
- **Tune what the AI focuses on:** edit `IRR_CONTEXT` and the per-field `prompt`
  text in `fields.py`.

## The safety guarantee

Your notes live in `my_*` database columns; AI suggestions live in `ai_*` columns.
The export code (`_paper_to_markdown` in `main.py`) reads `my_*` only and never
reads `ai_*`. That separation is structural, not a matter of remembering to be
careful.
