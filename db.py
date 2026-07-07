"""
The database. One SQLite file, `irr.db`, sitting next to this script.

SQLite is a database that lives in a single file — no server to run, nothing
to install. Everything here is plain Python's built-in `sqlite3` module.

The safety-critical design: your notes (my_*) and Claude's suggestions (ai_*)
live in DIFFERENT columns. Exports read ONLY the my_* columns, so AI text can
never leak into your final work.
"""

import sqlite3
from pathlib import Path

from fields import ADMIN_COLUMNS, FIELD_KEYS

DB_PATH = Path(__file__).parent / "irr.db"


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


def add_paper(meta: dict) -> int:
    """Insert a new paper from auto-fetched admin metadata. Returns its id."""
    cols = [c for c in ADMIN_COLUMNS if c in meta]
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


def list_papers() -> list[sqlite3.Row]:
    with get_connection() as conn:
        return conn.execute(
            "SELECT * FROM papers ORDER BY created_at DESC"
        ).fetchall()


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
