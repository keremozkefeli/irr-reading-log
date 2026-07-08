"""
The database. One SQLite file, `irr.db`, sitting next to this script.

SQLite is a database that lives in a single file — no server to run, nothing
to install. Everything here is plain Python's built-in `sqlite3` module.

The safety-critical design: your notes (my_*) and Claude's suggestions (ai_*)
live in DIFFERENT columns. Exports read ONLY the my_* columns, so AI text can
never leak into your final work.
"""

import os
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

from fields import ADMIN_COLUMNS, FIELD_KEYS, ITEM_TYPE_VALUES

# The database file. Override with IRR_DB_PATH for testing so a test run can
# never touch your real irr.db.
DB_PATH = Path(os.environ.get("IRR_DB_PATH", Path(__file__).parent / "irr.db"))


def _build_create_table_sql() -> str:
    """Build the CREATE TABLE statement from the field definitions.

    Columns come out in three clearly separated groups so the schema is easy
    to read if you ever open irr.db directly.
    """
    lines = [
        "id INTEGER PRIMARY KEY AUTOINCREMENT",
        "created_at TEXT NOT NULL DEFAULT (datetime('now'))",
        # Workflow status: has the PDF been added to NotebookLM yet? (0 = no, 1 = yes)
        # A tracker only — never touched by exports.
        "in_notebooklm INTEGER NOT NULL DEFAULT 0",
        # What kind of source this is: paper / article / book / other.
        "item_type TEXT NOT NULL DEFAULT 'paper'",
        # Optional full text you paste or upload (for paywalled / no-abstract
        # sources). Source material for the AI to read — NEVER exported.
        "full_text TEXT",
    ]
    # Group A: admin metadata (auto-filled, single copy)
    for col in ADMIN_COLUMNS:
        col_type = "INTEGER" if col in ("year", "citation_count") else "TEXT"
        lines.append(f"{col} {col_type}")
    # Group B: AI cross-check (one column per field, prefixed ai_)
    for key in FIELD_KEYS:
        lines.append(f"ai_{key} TEXT")
    # Group C: My notes (one column per field, prefixed my_) — the ONLY export source
    for key in FIELD_KEYS:
        lines.append(f"my_{key} TEXT")
    cols = ",\n    ".join(lines)
    return f"CREATE TABLE IF NOT EXISTS papers (\n    {cols}\n)"


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # rows behave like dicts: row["title"]
    return conn


def init_db() -> None:
    """Create the table if it doesn't exist, and run small migrations.

    Safe to call on every startup — it never drops or rewrites your data.
    """
    with get_connection() as conn:
        conn.execute(_build_create_table_sql())
        _migrate(conn)


def _migrate(conn: sqlite3.Connection) -> None:
    """Add any columns that a database created by an older version is missing."""
    existing = {row[1] for row in conn.execute("PRAGMA table_info(papers)")}
    # Added in the NotebookLM-status update. ALTER TABLE keeps existing rows.
    if "in_notebooklm" not in existing:
        conn.execute(
            "ALTER TABLE papers ADD COLUMN in_notebooklm INTEGER NOT NULL DEFAULT 0"
        )
    # Added in the item-type update. Existing rows default to 'paper'.
    if "item_type" not in existing:
        conn.execute(
            "ALTER TABLE papers ADD COLUMN item_type TEXT NOT NULL DEFAULT 'paper'"
        )
    # Added in the full-text update. Existing rows get NULL (no full text yet).
    if "full_text" not in existing:
        conn.execute("ALTER TABLE papers ADD COLUMN full_text TEXT")


def add_paper(meta: dict) -> int:
    """Insert a new paper from auto-fetched admin metadata. Returns its id."""
    # item_type is auto-detected during lookup; the rest are admin metadata.
    insertable = ADMIN_COLUMNS + ["item_type"]
    cols = [c for c in insertable if c in meta and meta[c] is not None]
    placeholders = ", ".join("?" for _ in cols)
    col_names = ", ".join(cols)
    values = [meta.get(c) for c in cols]
    with get_connection() as conn:
        cur = conn.execute(
            f"INSERT INTO papers ({col_names}) VALUES ({placeholders})", values
        )
        return cur.lastrowid


def get_paper(paper_id: int) -> sqlite3.Row | None:
    with get_connection() as conn:
        return conn.execute(
            "SELECT * FROM papers WHERE id = ?", (paper_id,)
        ).fetchone()


def list_papers(item_type: str | None = None) -> list[sqlite3.Row]:
    """List papers, optionally filtered to one item_type ('paper'/'article'/…).

    Pass None or 'all' for everything.
    """
    with get_connection() as conn:
        if item_type and item_type != "all":
            return conn.execute(
                "SELECT * FROM papers WHERE item_type = ? ORDER BY created_at DESC",
                (item_type,),
            ).fetchall()
        return conn.execute(
            "SELECT * FROM papers ORDER BY created_at DESC"
        ).fetchall()


def type_counts() -> dict[str, int]:
    """How many of each item_type — used for the filter-tab counts."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT item_type, COUNT(*) FROM papers GROUP BY item_type"
        ).fetchall()
    return {r[0]: r[1] for r in rows}


def save_my_notes(paper_id: int, notes: dict) -> None:
    """Save YOUR notes. Only writes my_* columns — never touches ai_* or admin."""
    updates = []
    values = []
    for key in FIELD_KEYS:
        if key in notes:
            updates.append(f"my_{key} = ?")
            values.append(notes[key])
    if not updates:
        return
    values.append(paper_id)
    with get_connection() as conn:
        conn.execute(
            f"UPDATE papers SET {', '.join(updates)} WHERE id = ?", values
        )


def save_ai_check(paper_id: int, suggestions: dict) -> None:
    """Save Claude's cross-check. Only writes ai_* columns — never my_* or admin."""
    updates = []
    values = []
    for key in FIELD_KEYS:
        if key in suggestions:
            updates.append(f"ai_{key} = ?")
            values.append(suggestions[key])
    if not updates:
        return
    values.append(paper_id)
    with get_connection() as conn:
        conn.execute(
            f"UPDATE papers SET {', '.join(updates)} WHERE id = ?", values
        )


# Admin fields you're allowed to correct by hand (when a lookup grabs the wrong
# record, or you're entering something not in any database).
_EDITABLE_META = ["title", "authors", "year", "venue", "doi", "url"]


def save_metadata(paper_id: int, data: dict) -> None:
    """Update admin metadata you've corrected by hand. Only touches the fields
    in _EDITABLE_META — never notes, AI suggestions, or full text."""
    updates, values = [], []
    for col in _EDITABLE_META:
        if col not in data:
            continue
        val = data[col]
        if col == "year":
            try:
                val = int(str(val).strip()) if str(val).strip() else None
            except ValueError:
                val = None
        else:
            val = (str(val).strip() or None) if val is not None else None
        updates.append(f"{col} = ?")
        values.append(val)
    if not updates:
        return
    values.append(paper_id)
    with get_connection() as conn:
        conn.execute(
            f"UPDATE papers SET {', '.join(updates)} WHERE id = ?", values
        )


def backup_db(keep: int = 15) -> Path | None:
    """Copy the database to backups/irr-<timestamp>.db and keep the newest few.

    Returns the backup's path (or None if there's no database yet).
    """
    if not DB_PATH.exists():
        return None
    backups_dir = DB_PATH.parent / "backups"
    backups_dir.mkdir(exist_ok=True)
    dest = backups_dir / f"irr-{datetime.now():%Y%m%d-%H%M%S}.db"
    shutil.copy2(DB_PATH, dest)
    # Keep only the most recent `keep` snapshots.
    for old in sorted(backups_dir.glob("irr-*.db"))[:-keep]:
        old.unlink()
    return dest


def save_full_text(paper_id: int, text: str) -> None:
    """Store pasted/extracted full text for a source. Empty string clears it."""
    with get_connection() as conn:
        conn.execute(
            "UPDATE papers SET full_text = ? WHERE id = ?",
            (text or None, paper_id),
        )


def set_item_type(paper_id: int, value: str) -> bool:
    """Change a source's type. Returns False (and does nothing) if invalid."""
    if value not in ITEM_TYPE_VALUES:
        return False
    with get_connection() as conn:
        conn.execute(
            "UPDATE papers SET item_type = ? WHERE id = ?", (value, paper_id)
        )
    return True


def set_notebooklm(paper_id: int, value: bool) -> None:
    """Mark whether this paper's PDF has been added to NotebookLM yet."""
    with get_connection() as conn:
        conn.execute(
            "UPDATE papers SET in_notebooklm = ? WHERE id = ?",
            (1 if value else 0, paper_id),
        )


def delete_paper(paper_id: int) -> None:
    with get_connection() as conn:
        conn.execute("DELETE FROM papers WHERE id = ?", (paper_id,))
