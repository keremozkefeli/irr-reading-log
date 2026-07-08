"""
Single source of truth for the deep-thinking fields.

Every field below gets TWO database columns:
  - ai_<key>   -> Claude's cross-check suggestion (stored separately, NEVER exported)
  - my_<key>   -> your own notes (the ONLY thing exports read)

If you ever want to add, remove, or rename a field, edit this list ONLY.
db.py, ai.py, and the templates all read from here, so they stay in sync
automatically. (After changing this list, delete irr.db so the database is
rebuilt with the new columns — or add the columns by hand if you have data.)

Each field is a dict:
  key    -> short name used for the database column and HTML ids
  label  -> what you see in the UI
  help    -> one-line hint shown under the field
  prompt -> the instruction Claude gets for its cross-check on this field
"""

# Your research context, injected into every AI call so its suggestions are
# tailored to your IRR rather than generic. Edit freely.
IRR_CONTEXT = (
    "The reader is Kerem Ozkefeli, an MSc Economics & Strategy student at "
    "Imperial College Business School. His Individual Research Report (IRR) asks "
    "whether the debt-financed AI infrastructure ecosystem is developing "
    "bank-like fragilities and what that means for systemic risk. A central "
    "thread is comparing a potential AI-infrastructure bubble burst to the "
    "dot-com bubble and the 2008 global financial crisis. His supervisor is "
    "Dr Veronica De Falco. Supervisor's warning: AI misses precise insights in "
    "finance papers, so these suggestions are a CROSS-CHECK only and must never "
    "be copied into the final submission."
)

FIELDS = [
    {
        "key": "core_argument",
        "label": "Core Argument / Thesis",
        "help": "The paper's central claim, in one or two sentences.",
        "prompt": (
            "State the paper's central argument or thesis in 1-3 sentences. "
            "Be precise about what the authors actually claim, not what the "
            "topic is."
        ),
    },
    {
        "key": "methodology",
        "label": "Methodology & Data",
        "help": "What method and data the paper uses — useful for judging rigour.",
        "prompt": (
            "Describe the paper's methodology and data: empirical vs theoretical, "
            "the model or identification strategy, the dataset and time period. "
            "Flag anything that affects how much weight the findings can bear."
        ),
    },
    {
        "key": "key_findings",
        "label": "Key Findings",
        "help": "The main results.",
        "prompt": (
            "List the paper's main findings or results as concise bullet points. "
            "Include magnitudes or directions where the abstract gives them."
        ),
    },
    {
        "key": "gaps",
        "label": "What They Don't Examine (Gaps)",
        "help": "Blind spots, unexamined assumptions, and limitations.",
        "prompt": (
            "Identify what the paper does NOT examine: unexamined assumptions, "
            "scope limitations, omitted mechanisms, or questions a systemic-risk "
            "reader would want answered but the paper leaves open. Be specific "
            "and critical."
        ),
    },
    {
        "key": "relevance",
        "label": "Relevance to My IRR",
        "help": "How this connects to the AI-infrastructure-fragility argument (and dot-com / GFC parallels).",
        "prompt": (
            "Explain how this paper connects to the IRR's question about bank-like "
            "fragilities in the debt-financed AI infrastructure ecosystem. Where "
            "relevant, note whether it supports, complicates, or supplies a "
            "parallel to the dot-com bubble or the 2008 global financial crisis."
        ),
    },
    {
        "key": "supervisor_notes",
        "label": "Notes for Supervisor (Dr De Falco)",
        "help": "Points worth raising in supervision.",
        "prompt": (
            "Suggest 1-3 points about this paper worth raising with the supervisor: "
            "a tension to resolve, a methodological caveat to sanity-check, or a "
            "way the paper could sharpen the IRR's argument."
        ),
    },
]

# The kinds of source you can log. Auto-detected on add, editable afterwards.
# Add a new kind here (value must be lowercase, no spaces) and it shows up in the
# badges, the filter tabs, and the type dropdown automatically.
ITEM_TYPES = [
    {"value": "paper", "label": "Paper", "badge": "bg-blue-100 text-blue-700"},
    {"value": "article", "label": "Article", "badge": "bg-amber-100 text-amber-700"},
    {"value": "book", "label": "Book", "badge": "bg-emerald-100 text-emerald-700"},
    {"value": "podcast", "label": "Podcast", "badge": "bg-fuchsia-100 text-fuchsia-700"},
    {"value": "other", "label": "Other", "badge": "bg-slate-100 text-slate-600"},
]
ITEM_TYPE_VALUES = [t["value"] for t in ITEM_TYPES]
ITEM_TYPE_MAP = {t["value"]: t for t in ITEM_TYPES}

# Convenience lists used elsewhere.
FIELD_KEYS = [f["key"] for f in FIELDS]

# Admin metadata columns (auto-filled from public APIs). These are facts, not
# analysis, so there is only one copy of each — no ai_/my_ split.
ADMIN_COLUMNS = [
    "title",
    "authors",
    "year",
    "venue",
    "doi",
    "url",
    "abstract",
    "citation_count",
    "source_api",
]
