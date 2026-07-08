"""
The web app. Run it with:

    uvicorn main:app --reload

then open http://localhost:8000 in your browser.

FastAPI is a Python library for building web apps. Each function below decorated
with @app.get / @app.post is one "route" — a URL the browser can visit or send
data to.
"""

from pathlib import Path

from dotenv import load_dotenv

# Load your API key (and any other settings) from a local .env file BEFORE the
# rest of the app starts. This is what "connects" the app to your Anthropic key
# no matter how you launch it — double-click, uvicorn, anything.
load_dotenv(Path(__file__).parent / ".env")

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import (
    FileResponse,
    HTMLResponse,
    JSONResponse,
    PlainTextResponse,
    RedirectResponse,
)
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

import ai
import api_clients
import db
from fields import FIELDS, FIELD_KEYS, ITEM_TYPES, ITEM_TYPE_MAP, ITEM_TYPE_VALUES

app = FastAPI(title="IRR Reading Log")
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")


@app.on_event("startup")
def _startup() -> None:
    db.init_db()
    # Snapshot the database on every launch (keeps the newest 15 in backups/).
    try:
        db.backup_db()
    except Exception:
        pass  # a failed backup must never stop the app from starting


# --------------------------------------------------------------------------- #
# Pages
# --------------------------------------------------------------------------- #
@app.get("/", response_class=HTMLResponse)
def home(request: Request, type: str = "all"):
    counts = db.type_counts()
    return templates.TemplateResponse(
        request,
        "list.html",
        {
            "papers": db.list_papers(type),
            "current_type": type,
            "counts": counts,
            "total": sum(counts.values()),
            "item_types": ITEM_TYPES,
            "item_type_map": ITEM_TYPE_MAP,
        },
    )


@app.post("/papers/review", response_class=HTMLResponse)
def review_new(request: Request, query: str = Form(...)):
    """Step 1 of adding: look up the link/title, then show the extracted fields
    for you to approve or edit BEFORE anything is saved (like a citation site)."""
    meta = api_clients.lookup(query)
    return templates.TemplateResponse(
        request, "review.html", {"meta": meta, "item_types": ITEM_TYPES}
    )


@app.get("/papers/manual", response_class=HTMLResponse)
def manual_entry(request: Request):
    """Open a blank review form to type a source in by hand (nothing to look up)."""
    meta = {"item_type": "article", "source_api": "entered by hand"}
    return templates.TemplateResponse(
        request, "review.html", {"meta": meta, "item_types": ITEM_TYPES}
    )


def _clean(s: str) -> str | None:
    s = (s or "").strip()
    return s or None


def _to_int(s: str) -> int | None:
    s = (s or "").strip()
    try:
        return int(s) if s else None
    except ValueError:
        return None


@app.post("/papers")
def create_paper(
    title: str = Form(""),
    authors: str = Form(""),
    year: str = Form(""),
    venue: str = Form(""),
    doi: str = Form(""),
    url: str = Form(""),
    abstract: str = Form(""),
    citation_count: str = Form(""),
    source_api: str = Form(""),
    item_type: str = Form("paper"),
):
    """Step 2 of adding: save the fields you approved/edited on the review page."""
    meta = {
        "title": _clean(title),
        "authors": _clean(authors),
        "year": _to_int(year),
        "venue": _clean(venue),
        "doi": _clean(doi),
        "url": _clean(url),
        "abstract": _clean(abstract),
        "citation_count": _to_int(citation_count),
        "source_api": _clean(source_api),
        "item_type": item_type if item_type in ITEM_TYPE_VALUES else "paper",
    }
    paper_id = db.add_paper(meta)
    return RedirectResponse(url=f"/papers/{paper_id}", status_code=303)


@app.get("/papers/{paper_id}", response_class=HTMLResponse)
def paper_detail(request: Request, paper_id: int):
    paper = db.get_paper(paper_id)
    if paper is None:
        return RedirectResponse(url="/", status_code=303)
    return templates.TemplateResponse(
        request,
        "detail.html",
        {"paper": paper, "fields": FIELDS, "item_types": ITEM_TYPES},
    )


# --------------------------------------------------------------------------- #
# Actions (called by the page's JavaScript, return JSON)
# --------------------------------------------------------------------------- #
@app.post("/papers/{paper_id}/notes")
async def save_notes(paper_id: int, request: Request):
    """Save YOUR notes (my_* columns only)."""
    data = await request.json()
    notes = {k: data.get(k, "") for k in FIELD_KEYS}
    db.save_my_notes(paper_id, notes)
    return JSONResponse({"ok": True})


@app.post("/papers/{paper_id}/ai")
def run_ai_check(paper_id: int):
    """Run Claude's cross-check (ai_* columns only) and return the suggestions."""
    paper = db.get_paper(paper_id)
    if paper is None:
        return JSONResponse({"ok": False, "error": "Paper not found"}, status_code=404)
    try:
        suggestions = ai.generate_cross_check(dict(paper))
    except Exception as exc:  # surface a readable error to the page
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=500)
    db.save_ai_check(paper_id, suggestions)
    return JSONResponse({"ok": True, "suggestions": suggestions})


@app.post("/papers/{paper_id}/metadata")
async def save_metadata(paper_id: int, request: Request):
    """Save hand-corrected admin metadata (title/authors/year/venue/doi/url)."""
    data = await request.json()
    db.save_metadata(paper_id, data)
    return JSONResponse({"ok": True})


@app.get("/backup")
def download_backup():
    """Snapshot the database and download the copy, so you always have a spare."""
    dest = db.backup_db()
    if dest is None:
        return PlainTextResponse("No database to back up yet.", status_code=404)
    return FileResponse(
        dest, filename=dest.name, media_type="application/octet-stream"
    )


@app.post("/papers/{paper_id}/fulltext")
async def save_full_text(paper_id: int, request: Request):
    """Save pasted full text for a source (e.g. a paywalled paper)."""
    data = await request.json()
    text = str(data.get("full_text", ""))
    db.save_full_text(paper_id, text)
    return JSONResponse({"ok": True, "chars": len(text.strip())})


@app.post("/papers/{paper_id}/fulltext/pdf")
async def upload_pdf(paper_id: int, file: UploadFile = File(...)):
    """Extract text from an uploaded PDF and store it as the source's full text."""
    try:
        raw = await file.read()
        text = api_clients.extract_pdf_text(raw)
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
    if not text:
        return JSONResponse(
            {"ok": False, "error": "No text found — this looks like a scanned/image "
             "PDF. Paste the text in manually instead."},
            status_code=422,
        )
    db.save_full_text(paper_id, text)
    return JSONResponse({"ok": True, "text": text, "chars": len(text)})


@app.post("/papers/{paper_id}/type")
async def set_item_type(paper_id: int, request: Request):
    """Change a source's type (paper/article/book/other). Called by the dropdown."""
    data = await request.json()
    ok = db.set_item_type(paper_id, str(data.get("item_type", "")))
    return JSONResponse({"ok": ok}, status_code=200 if ok else 400)


@app.post("/papers/{paper_id}/notebooklm")
async def toggle_notebooklm(paper_id: int, request: Request):
    """Flip the 'added to NotebookLM' flag. Called by the checkboxes."""
    data = await request.json()
    db.set_notebooklm(paper_id, bool(data.get("in_notebooklm")))
    return JSONResponse({"ok": True})


@app.post("/papers/{paper_id}/delete")
def delete_paper(paper_id: int):
    db.delete_paper(paper_id)
    return RedirectResponse(url="/", status_code=303)


# --------------------------------------------------------------------------- #
# Export — reads MY NOTES ONLY. Never touches ai_* columns. Non-negotiable.
# --------------------------------------------------------------------------- #
@app.get("/export", response_class=PlainTextResponse)
def export_all():
    md = "\n\n---\n\n".join(_paper_to_markdown(p) for p in db.list_papers())
    header = "# IRR Reading Log — My Notes\n\n"
    return PlainTextResponse(
        header + (md or "_No papers yet._\n"),
        headers={"Content-Disposition": "attachment; filename=irr-notes.md"},
        media_type="text/markdown",
    )


@app.get("/export.csv")
def export_csv():
    """Whole log as a spreadsheet (Excel-friendly). Bibliographic fields + your
    notes. NEVER includes the AI Cross-Check or stored full text."""
    import csv
    import io

    buf = io.StringIO()
    writer = csv.writer(buf)
    header = (
        ["Type", "Title", "Authors", "Year", "Venue", "DOI", "URL",
         "Citations", "In NotebookLM"]
        + [f["label"] for f in FIELDS]  # your notes columns (my_* only)
    )
    writer.writerow(header)
    for p in db.list_papers():
        row = [
            p["item_type"], p["title"], p["authors"], p["year"], p["venue"],
            p["doi"], p["url"], p["citation_count"],
            "yes" if p["in_notebooklm"] else "no",
        ]
        row += [p[f"my_{f['key']}"] for f in FIELDS]
        writer.writerow(row)
    return PlainTextResponse(
        buf.getvalue(),
        headers={"Content-Disposition": "attachment; filename=irr-log.csv"},
        media_type="text/csv",
    )


@app.get("/papers/{paper_id}/export", response_class=PlainTextResponse)
def export_one(paper_id: int):
    paper = db.get_paper(paper_id)
    if paper is None:
        return PlainTextResponse("Not found", status_code=404)
    return PlainTextResponse(
        _paper_to_markdown(paper),
        headers={"Content-Disposition": f"attachment; filename=paper-{paper_id}.md"},
        media_type="text/markdown",
    )


def _paper_to_markdown(paper) -> str:
    """Build the Markdown for one paper from ADMIN facts + MY NOTES only.

    This function deliberately reads paper['my_<key>'] and NEVER paper['ai_<key>'].
    """
    lines = [f"## {paper['title'] or 'Untitled'}"]
    meta_bits = []
    if paper["authors"]:
        meta_bits.append(paper["authors"])
    if paper["year"]:
        meta_bits.append(str(paper["year"]))
    if paper["venue"]:
        meta_bits.append(paper["venue"])
    if meta_bits:
        lines.append("*" + " · ".join(meta_bits) + "*")
    if paper["doi"]:
        lines.append(f"DOI: {paper['doi']}")
    if paper["citation_count"] is not None:
        lines.append(f"Citations: {paper['citation_count']}")
    lines.append("")

    for f in FIELDS:
        note = paper[f"my_{f['key']}"]
        if note and note.strip():
            lines.append(f"### {f['label']}")
            lines.append(note.strip())
            lines.append("")

    return "\n".join(lines).strip()
