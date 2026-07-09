"""
Bulk-import a list of sources into the log.

Usage:
    python bulk_import.py my_list.txt

The file is one source per line. Each line can be a DOI, a link, or a title.
Optionally start a line with a type so it lands in the right bucket:

    podcast | https://podcasts.apple.com/...
    book | 10.1515/9781400830244
    article | https://www.wsj.com/...
    paper | 10.1016/j.jfineco.2011.03.016
    A plain title with no tag is fine too.

Blank lines and lines starting with # are ignored.

It prints a report so you can spot anything that resolved wrong:
  [ ok ]            — found via a DOI or a readable link (high confidence)
  [ CHECK ]         — matched from a title alone; verify it's the right record
  [ NEEDS INFO ]    — nothing found; the entry is created blank to fill in by hand
"""

import re
import sys
import time

import api_clients
import db
from fields import ITEM_TYPE_VALUES

_TYPE_PREFIX = re.compile(r"^(paper|article|book|podcast|other)\s*[|:]\s*(.+)$", re.I)


def parse_line(line: str):
    """Return (type_or_None, identifier) for a line, or None to skip it."""
    line = line.strip()
    if not line or line.startswith("#"):
        return None
    m = _TYPE_PREFIX.match(line)
    if m:
        return m.group(1).lower(), m.group(2).strip()
    return None, line


def _confidence(identifier: str, meta: dict) -> str:
    if not meta.get("title"):
        return "NEEDS INFO"
    has_doi = bool(api_clients._DOI_RE.search(identifier))
    if has_doi or identifier.startswith("http"):
        return "ok"
    return "CHECK"


def import_items(lines) -> list[dict]:
    """Import each line; return a report list. Writes to the current database."""
    db.init_db()
    report = []
    for raw in lines:
        parsed = parse_line(raw)
        if parsed is None:
            continue
        item_type, identifier = parsed
        meta = api_clients.lookup(identifier)
        if item_type in ITEM_TYPE_VALUES:
            meta["item_type"] = item_type
        paper_id = db.add_paper(meta)
        report.append({
            "id": paper_id,
            "given": identifier,
            "title": meta.get("title") or "—",
            "type": meta.get("item_type"),
            "via": meta.get("source_api"),
            "flag": _confidence(identifier, meta),
        })
        time.sleep(0.3)  # be polite to the public APIs
    return report


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python bulk_import.py <list.txt>")
        sys.exit(1)
    with open(sys.argv[1], encoding="utf-8") as fh:
        rows = import_items(fh.read().splitlines())
    print()
    for r in rows:
        print(f"[{r['flag']:>10}] #{r['id']:<3} {r['type']:<8} {r['title'][:60]}")
    n = len(rows)
    checks = sum(1 for r in rows if r["flag"] != "ok")
    print(f"\n{n} imported. {checks} to review (CHECK / NEEDS INFO). "
          f"Open the app and fix those with 'Edit details'.")
