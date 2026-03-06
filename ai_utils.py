# ============================================================
#  ai_utils.py — Groq-powered AI generation (summaries)
# ============================================================

import re
import json

from groq import Groq

from config import GROQ_API_KEY, GROQ_SUMMARY_MODEL, PERSONAL_RESEARCH_CONTEXT

groq_client = Groq(api_key=GROQ_API_KEY)


def generate_personalized_summary(
    title:                str,
    abstract:             str | None,
    venue_raw:            str,
    category_options:     list[str],
    published_at_options: list[str],
) -> dict | None:
    """
    Call the Groq LLM to produce a structured JSON response containing:
      - summary (2-3 sentences)
      - categories (up to 4 from the allowed list)
      - published_at (matched or new abbreviation)
      - published_at_is_new (bool)
      - design_choices (3 bullet points)
      - questions (3 inquisitive questions)

    Returns parsed dict or None on failure.
    """
    if not abstract:
        return None

    categories_list    = "\n".join(f"- {c}" for c in category_options)
    published_at_list  = "\n".join(f"- {p}" for p in published_at_options)

    prompt = f"""
You are analyzing a research paper for a Robotics/Embodied AI researcher.

Paper: {title}
Abstract: {abstract}
Venue (may be abbreviated or partial): {venue_raw}

Context: {PERSONAL_RESEARCH_CONTEXT}

---

TASK 1 - Categories
Pick up to 4 from this exact list that best describe this paper:
{categories_list}

TASK 2 - Published At
The venue above may be a full name or abbreviation like "CVPR", "ICRA", "NeurIPS", "arXiv" etc.
First, try to match it to one of these existing options:
{published_at_list}

If nothing matches, generate a clean, well-known abbreviation for the venue yourself
(e.g. "ICLR", "CoRL", "IROS", "RSS", "arXiv"). This will be added as a new option.
Never return null — always return either a matched option or a new abbreviation.

---

Respond ONLY in this exact JSON format (no markdown, no preamble):
{{
  "summary": "2-3 sentence summary of the paper",
  "categories": ["Category1", "Category2"],
  "published_at": "Matched or new abbreviation",
  "published_at_is_new": true or false,
  "design_choices": [
    "Interesting design choice or architectural decision #1",
    "Interesting design choice or architectural decision #2",
    "Interesting design choice or architectural decision #3"
  ],
  "questions": [
    "Inquisitive question that the paper raises or answers #1",
    "Inquisitive question that the paper raises or answers #2",
    "Inquisitive question that the paper raises or answers #3"
  ]
}}
"""

    try:
        response = groq_client.chat.completions.create(
            model=GROQ_SUMMARY_MODEL,
            messages=[{"role": "user", "content": prompt}],
        )
        raw    = response.choices[0].message.content.strip()
        raw    = re.sub(r'```json|```', '', raw).strip()
        parsed = json.loads(raw)

        # Sanitise categories — only valid options, max 4
        valid_categories = set(category_options)
        parsed["categories"] = [
            c for c in parsed.get("categories", []) if c in valid_categories
        ][:4]

        if not parsed.get("published_at"):
            parsed["published_at"]        = None
            parsed["published_at_is_new"] = False

        return parsed

    except json.JSONDecodeError as exc:
        print(f"  [!] JSON parse error: {exc}")
        return None
    except Exception as exc:
        print(f"  [!] AI Error: {exc}")
        return None
