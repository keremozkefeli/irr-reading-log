"""
The AI Cross-Check. Sends a paper's metadata + abstract to Claude (Opus 4.8)
and gets back a suggestion for every deep-thinking field.

IMPORTANT: nothing here writes to your notes. The caller stores the result in
the ai_* columns only. This is the "second opinion" you compare against — per
your supervisor's guidance, it must never end up in your submission.

Needs an Anthropic API key. Set it before running:
    export ANTHROPIC_API_KEY="sk-ant-..."
"""

import os

import anthropic

from fields import FIELDS, IRR_CONTEXT

MODEL = "claude-opus-4-8"  # Change this one line to swap models (e.g. claude-sonnet-5).

# Build a JSON schema so Claude is forced to return exactly the fields we expect.
# structured outputs = the response is guaranteed valid JSON matching this shape.
_SCHEMA = {
    "type": "object",
    "properties": {
        f["key"]: {"type": "string", "description": f["prompt"]} for f in FIELDS
    },
    "required": [f["key"] for f in FIELDS],
    "additionalProperties": False,
}

_SYSTEM = (
    "You are a critical reading assistant for a Master's Individual Research "
    "Report in finance/economics. " + IRR_CONTEXT + " "
    "For each requested field, give a concise, specific, intellectually honest "
    "cross-check. Prefer precision over coverage. If the abstract is thin and "
    "you cannot support a claim, say so plainly rather than inventing detail. "
    "Never flatter. Your job is to catch what the reader might miss, not to "
    "write their report for them. "
    "The source may be a scholarly paper, a news or opinion article, or a book. "
    "Adapt each field sensibly to what it is — e.g. for a news article, "
    "'Methodology & Data' means how it is reported and sourced, and 'Core "
    "Argument' means the line the author is pushing."
)


def generate_cross_check(paper: dict) -> dict:
    """Return {field_key: suggestion_text} for every field. Raises on API error."""
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise RuntimeError(
            "No Anthropic API key found. Add it to the .env file in the "
            "irr-reading-log folder (ANTHROPIC_API_KEY=sk-ant-...), then restart "
            "the app. See the README for details."
        )
    client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the environment

    paper_block = _format_paper(paper)
    field_list = "\n".join(f"- {f['label']}: {f['prompt']}" for f in FIELDS)

    user_message = (
        f"Here is the paper:\n\n{paper_block}\n\n"
        f"Produce your cross-check for each of these fields:\n{field_list}"
    )

    response = client.messages.create(
        model=MODEL,
        max_tokens=16000,
        thinking={"type": "adaptive"},  # let Claude think as much as the paper needs
        system=_SYSTEM,
        messages=[{"role": "user", "content": user_message}],
        output_config={"format": {"type": "json_schema", "schema": _SCHEMA}},
    )

    # With output_config.format, the first text block is guaranteed valid JSON.
    import json

    text = next(b.text for b in response.content if b.type == "text")
    return json.loads(text)


# Cap how much full text we send, as a safety net against a pathologically huge
# paste. ~500k characters is roughly a 300-page book — far more than any paper.
_MAX_FULLTEXT_CHARS = 500_000


def _format_paper(paper: dict) -> str:
    """Turn a paper row into a readable block for the prompt.

    Prefers the full text (pasted/uploaded) when available, so paywalled sources
    with no abstract still get a real cross-check; otherwise uses the abstract.
    """
    def field(label, value):
        return f"{label}: {value}" if value else None

    parts = [
        field("Type", (paper.get("item_type") or "paper").capitalize()),
        field("Title", paper.get("title")),
        field("Authors", paper.get("authors")),
        field("Year", paper.get("year")),
        field("Venue", paper.get("venue")),
        field("Citations", paper.get("citation_count")),
    ]

    full_text = (paper.get("full_text") or "").strip()
    if full_text:
        parts.append(field("Full text", full_text[:_MAX_FULLTEXT_CHARS]))
    else:
        parts.append(field("Abstract", paper.get("abstract") or "(no abstract available)"))

    return "\n".join(p for p in parts if p)
