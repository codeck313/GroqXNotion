# ============================================================
#  config.py — All configuration constants in one place
# ============================================================

NOTION_TOKEN   = "<TODO>"
DATABASE_ID    = "<TODO>"
GROQ_API_KEY   = "<TODO>"

# Pipeline behaviour
DRY_RUN = False
RETRIES = 5
BACKOFF = 2

# Groq model used for both summarisation and chat
GROQ_SUMMARY_MODEL = "llama-3.3-70b-versatile"
GROQ_CHAT_MODEL    = "llama-3.3-70b-versatile"

# ── Personal research lens injected into every summary prompt ──────────────
PERSONAL_RESEARCH_CONTEXT = """
<TODO>
"""
