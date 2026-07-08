"""
Fetches paper admin metadata (title, authors, year, venue, citations, abstract)
from free public APIs. No API key needed for any of these.

Lookup order:
  1. OpenAlex   — free, huge coverage, includes citation counts + abstracts.
  2. Crossref   — fallback, good for DOIs and journal articles.
  3. Web scrape — last resort: fetch the URL and pull <title> + meta tags.

You give it a DOI, a URL, an arXiv id, or just a paper title, and it works out
what to do.
"""

import io
import os
import re

import httpx
from bs4 import BeautifulSoup


def extract_pdf_text(data: bytes) -> str:
    """Pull the text out of an uploaded PDF's bytes. Empty string if none found.

    Works on text-based PDFs. Scanned/image-only PDFs have no extractable text —
    for those, paste the text in by hand instead.
    """
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    pages = [(page.extract_text() or "") for page in reader.pages]
    return "\n\n".join(pages).strip()

# A User-Agent is polite etiquette for OpenAlex/Crossref. Set CONTACT_EMAIL in
# your environment to join OpenAlex's faster "polite pool"; otherwise it's blank
# (still works fine for single-user use — no personal data hardcoded here).
_contact = os.environ.get("CONTACT_EMAIL")
_HEADERS = {
    "User-Agent": f"IRR-Reading-Log/1.0{f' (mailto:{_contact})' if _contact else ''}"
}
_TIMEOUT = 20.0

# Matches a DOI anywhere in the input (also works inside a URL).
_DOI_RE = re.compile(r"10\.\d{4,9}/[-._;()/:A-Za-z0-9]+", re.IGNORECASE)
_ARXIV_RE = re.compile(r"arxiv\.org/abs/([\w.\-/]+)|arXiv:([\w.\-/]+)", re.IGNORECASE)


def _classify(raw_type: str | None) -> str:
    """Map an OpenAlex/Crossref 'type' string to our simple item_type.

    Scholarly works default to 'paper'; anything book-shaped becomes 'book'.
    (You can always change it by hand on the paper's page.)
    """
    raw = (raw_type or "").lower()
    if "book" in raw or "monograph" in raw:
        return "book"
    return "paper"


def lookup(query: str) -> dict:
    """Main entry point. Returns a dict of admin metadata (some keys may be None).

    Always returns at least {title, url, source_api} so a paper can be saved
    even when every lookup fails — you can then type the details in by hand.
    """
    query = query.strip()

    doi_match = _DOI_RE.search(query)
    doi = doi_match.group(0).rstrip(".") if doi_match else None
    is_url = query.startswith("http")

    # 1. If there's a DOI (even inside a URL), the scholarly databases are best.
    if doi:
        meta = _openalex(f"https://api.openalex.org/works/doi:{doi}")
        if meta:
            return meta
        meta = _crossref(doi, query)
        if meta:
            return meta

    # 2. A URL with no usable DOI → READ THE PAGE. Never run a URL string as a
    #    title search against OpenAlex/Crossref: that returns a random unrelated
    #    paper (this was the bug behind wrong titles on pasted web links).
    if is_url:
        meta = _scrape(query)
        if meta and meta.get("title"):
            return meta
        return {
            "title": None,  # scrape blocked (e.g. paywall) — fill it in by hand
            "url": query,
            "doi": doi,
            "source_api": "web link (couldn't read the page — please fill in the details)",
            "item_type": "article",
        }

    # 3. Free text (a title): NOW a scholarly search is appropriate.
    meta = _openalex(
        "https://api.openalex.org/works",
        params={"search": query, "per_page": 1},
        is_search=True,
    )
    if meta:
        return meta
    meta = _crossref(None, query)
    if meta:
        return meta

    # 4. Nothing worked — return a stub so the source can still be created.
    return {
        "title": query[:300],
        "url": None,
        "doi": doi,
        "source_api": "manual (lookup failed — please fill in by hand)",
        "item_type": "article" if query.startswith("http") else "paper",
    }


# --------------------------------------------------------------------------- #
# OpenAlex
# --------------------------------------------------------------------------- #
def _openalex(url: str, params: dict | None = None, is_search: bool = False) -> dict | None:
    try:
        r = httpx.get(url, params=params, headers=_HEADERS, timeout=_TIMEOUT,
                      follow_redirects=True)
        r.raise_for_status()
        data = r.json()
        work = data["results"][0] if is_search else data
        if not work:
            return None
        return _parse_openalex(work)
    except Exception:
        return None


def _parse_openalex(work: dict) -> dict:
    authors = ", ".join(
        a["author"]["display_name"]
        for a in work.get("authorships", [])
        if a.get("author", {}).get("display_name")
    )
    host = work.get("primary_location") or {}
    source = host.get("source") or {}
    doi = work.get("doi", "")
    if doi:
        doi = doi.replace("https://doi.org/", "")
    return {
        "title": work.get("display_name"),
        "authors": authors or None,
        "year": work.get("publication_year"),
        "venue": source.get("display_name"),
        "doi": doi or None,
        "url": host.get("landing_page_url") or (f"https://doi.org/{doi}" if doi else None),
        "abstract": _openalex_abstract(work.get("abstract_inverted_index")),
        "citation_count": work.get("cited_by_count"),
        "source_api": "OpenAlex",
        "item_type": _classify(work.get("type")),
    }


def _openalex_abstract(inverted_index: dict | None) -> str | None:
    """OpenAlex stores abstracts as {word: [positions]}. Rebuild the text."""
    if not inverted_index:
        return None
    positions: list[tuple[int, str]] = []
    for word, idxs in inverted_index.items():
        for i in idxs:
            positions.append((i, word))
    positions.sort()
    return " ".join(word for _, word in positions) or None


# --------------------------------------------------------------------------- #
# Crossref
# --------------------------------------------------------------------------- #
def _crossref(doi: str | None, query: str) -> dict | None:
    try:
        if doi:
            url = f"https://api.crossref.org/works/{doi}"
            params = None
        else:
            url = "https://api.crossref.org/works"
            params = {"query.bibliographic": query, "rows": 1}
        r = httpx.get(url, params=params, headers=_HEADERS, timeout=_TIMEOUT,
                      follow_redirects=True)
        r.raise_for_status()
        data = r.json()["message"]
        work = data["items"][0] if "items" in data else data
        if not work:
            return None
        return _parse_crossref(work)
    except Exception:
        return None


def _parse_crossref(work: dict) -> dict:
    authors = ", ".join(
        f"{a.get('given', '')} {a.get('family', '')}".strip()
        for a in work.get("author", [])
    )
    title = work.get("title") or [None]
    container = work.get("container-title") or work.get("publisher") or [None]
    year = None
    for key in ("published-print", "published-online", "issued", "created"):
        parts = work.get(key, {}).get("date-parts")
        if parts and parts[0] and parts[0][0]:
            year = parts[0][0]
            break
    abstract = work.get("abstract")
    if abstract:  # Crossref abstracts contain JATS/XML tags — strip them.
        abstract = BeautifulSoup(abstract, "html.parser").get_text(" ", strip=True)
    return {
        "title": title[0] if isinstance(title, list) else title,
        "authors": authors or None,
        "year": year,
        "venue": container[0] if isinstance(container, list) else container,
        "doi": work.get("DOI"),
        "url": work.get("URL"),
        "abstract": abstract,
        "citation_count": work.get("is-referenced-by-count"),
        "source_api": "Crossref",
        "item_type": _classify(work.get("type")),
    }


# --------------------------------------------------------------------------- #
# Web scrape (last resort)
# --------------------------------------------------------------------------- #
def _scrape(url: str) -> dict | None:
    try:
        r = httpx.get(url, headers=_HEADERS, timeout=_TIMEOUT, follow_redirects=True)
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")

        def meta(*names) -> str | None:
            for name in names:
                tag = soup.find("meta", attrs={"name": name}) or soup.find(
                    "meta", attrs={"property": name}
                )
                if tag and tag.get("content"):
                    return tag["content"]
            return None

        title = meta("citation_title", "og:title", "twitter:title") or (
            soup.title.string.strip() if soup.title and soup.title.string else None
        )
        # Authors: scholarly citation_author tags first, else news byline tags.
        authors = soup.find_all("meta", attrs={"name": "citation_author"})
        author_str = ", ".join(a["content"] for a in authors if a.get("content")) or None
        if not author_str:
            author_str = meta("author", "article:author", "byl", "parsely-author")
        # Publication year from any of several common date tags.
        raw_date = meta(
            "citation_publication_date", "citation_date",
            "article:published_time", "date", "parsely-pub-date", "og:published_time",
        )
        year = None
        if raw_date:
            m = re.search(r"\d{4}", raw_date)
            year = int(m.group(0)) if m else None
        # Publisher / site name as the "venue" for a web article.
        venue = meta("citation_journal_title", "og:site_name")
        return {
            "title": title,
            "authors": author_str,
            "year": year,
            "venue": venue,
            "doi": meta("citation_doi"),
            "url": url,
            "abstract": meta("description", "og:description", "citation_abstract"),
            "citation_count": None,
            "source_api": "web page (scraped)",
            # A page not indexed by OpenAlex/Crossref is usually a web/news
            # article. If it has scholarly citation_* meta tags, call it a paper.
            "item_type": "paper" if meta("citation_title") else "article",
        }
    except Exception:
        return None
