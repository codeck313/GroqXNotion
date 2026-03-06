# ============================================================
#  chat.py — Chat with your Notion research database (token-efficient)
#
#  Special commands:
#    /list          — show all paper titles
#    /refresh       — reload papers from Notion mid-session
#    /clear         — reset conversation history
#    /top N         — change how many papers are injected (e.g. /top 20)
#    /exit  /quit   — quit
# ============================================================

import re
import sys
import textwrap
import argparse

from groq import Groq

from config       import GROQ_API_KEY, GROQ_CHAT_MODEL, PERSONAL_RESEARCH_CONTEXT
from notion_utils import fetch_all_papers

groq_client = Groq(api_key=GROQ_API_KEY)

# ── Constants ─────────────────────────────────────────────────────────────

MAX_HISTORY_TURNS = 6    # keep last N user/assistant pairs
DEFAULT_TOP_K     = 12   # papers fully expanded per query

# ── Relevance scoring (pure keyword, no extra deps) ───────────────────────

def _tokens(text: str) -> set:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def score_paper(paper: dict, query_tokens: set) -> int:
    title_tokens    = _tokens(paper.get("title", ""))
    summary_tokens  = _tokens(paper.get("key_findings", ""))
    category_tokens = _tokens(" ".join(paper.get("categories", [])))
    author_tokens   = _tokens(paper.get("authors", ""))
    return (
        2 * len(query_tokens & title_tokens)
        +   len(query_tokens & summary_tokens)
        +   len(query_tokens & category_tokens)
        +   len(query_tokens & author_tokens)
    )


STOPWORDS = {"what","which","how","are","is","the","a","an","in","of","and","or",
             "for","to","do","me","my","all","about","tell","show","list","give",
             "can","you","with","that","this","were","was","have","has","their"}

def select_relevant_papers(papers, query, top_k):
    query_tokens = _tokens(query)
    meaningful   = query_tokens - STOPWORDS
    if not meaningful:
        return papers[:top_k], papers[top_k:]
    scored = sorted(papers, key=lambda p: score_paper(p, meaningful), reverse=True)
    return scored[:top_k], scored[top_k:]


# ── Prompt builders ───────────────────────────────────────────────────────

def _format_paper(i, p):
    cats    = ", ".join(p["categories"]) if p["categories"] else "—"
    venue   = p["published_at"] or p["publication_date"] or "Unknown venue"
    summary = (p["key_findings"] or "No summary available.")[:300]
    return (
        f"[{i}] {p['title']}\n"
        f"    Authors : {p['authors'] or 'Unknown'}\n"
        f"    Venue   : {venue}   Tags: {cats}\n"
        f"    Summary : {summary}"
    )


def build_context_for_query(papers, query, top_k):
    top, rest = select_relevant_papers(papers, query, top_k)
    parts = [f"RELEVANT PAPERS ({len(top)} of {len(papers)} shown in full):\n"]
    for i, p in enumerate(top, 1):
        parts.append(_format_paper(i, p))
    if rest:
        parts.append(f"\nADDITIONAL PAPERS IN DATABASE (titles only, {len(rest)} papers):")
        for j, p in enumerate(rest, len(top) + 1):
            parts.append(f"  [{j}] {p['title']}")
    return "\n".join(parts)


def make_system_prompt():
    return textwrap.dedent(f"""
        You are an expert AI research assistant specialised in Robotics and Embodied AI.
        You help a researcher navigate and discuss their personal paper library stored in Notion.

        RESEARCHER'S LENS:
        {PERSONAL_RESEARCH_CONTEXT.strip()}

        INSTRUCTIONS:
        - The user's message includes the most relevant papers from their database.
          Use those as your primary source.
        - When citing, mention the paper title and venue/year.
        - Compare papers, identify themes, connections, and open questions where useful.
        - If the answer requires a paper not shown in full, say so and suggest the user
          ask specifically about it (its title is visible in the additional-papers list).
        - Keep answers concise but insightful; use bullet points for lists.
        - Never invent paper titles or authors not present in the database.
    """).strip()


def build_user_message(query, context):
    return f"{query}\n\n---\nPAPER CONTEXT:\n{context}"


# ── History management ────────────────────────────────────────────────────

def trim_history(history, max_turns):
    max_messages = max_turns * 2
    return history[-max_messages:] if len(history) > max_messages else history


# ── Chat loop ─────────────────────────────────────────────────────────────

def chat(papers, top_k):
    system_prompt = make_system_prompt()
    history       = []

    print("\n╔" + "═" * 60 + "╗")
    print(f"║  📚  Paper Chat  —  {len(papers)} papers loaded from Notion" +
          " " * max(0, 21 - len(str(len(papers)))) + "║")
    print(f"║  Injecting top {top_k} relevant papers per query" +
          " " * max(0, 35 - len(str(top_k))) + "║")
    print("╚" + "═" * 60 + "╝")
    print("  Commands: /list  /refresh  /clear  /top N  /exit\n")

    while True:
        try:
            user_input = input("You › ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n[Bye!]")
            break

        if not user_input:
            continue

        low = user_input.lower()

        if low in ("/exit", "/quit", "exit", "quit"):
            print("[Bye!]")
            break

        if low == "/list":
            print(f"\n{'─' * 52}")
            for i, p in enumerate(papers, 1):
                cats = f"  [{', '.join(p['categories'][:2])}]" if p["categories"] else ""
                print(f"  {i:>3}. {p['title']}{cats}")
            print(f"{'─' * 52}\n")
            continue

        if low == "/clear":
            history.clear()
            print("  [Conversation history cleared]\n")
            continue

        if low == "/refresh":
            print("  [Refreshing papers from Notion…]")
            papers = fetch_all_papers()
            history.clear()
            print(f"  [Done — {len(papers)} papers loaded. History reset.]\n")
            continue

        if low.startswith("/top "):
            try:
                top_k = int(low.split()[1])
                print(f"  [Now injecting top {top_k} papers per query]\n")
            except (ValueError, IndexError):
                print("  [Usage: /top N  e.g. /top 15]\n")
            continue

        # ── Normal query ──────────────────────────────────────────────────
        context  = build_context_for_query(papers, user_input, top_k)
        user_msg = build_user_message(user_input, context)
        history  = trim_history(history, MAX_HISTORY_TURNS)
        history.append({"role": "user", "content": user_msg})

        try:
            response = groq_client.chat.completions.create(
                model      = GROQ_CHAT_MODEL,
                messages   = [{"role": "system", "content": system_prompt}] + history,
                max_tokens = 1024,
            )
            reply = response.choices[0].message.content.strip()

        except Exception as exc:
            msg = str(exc)
            if "413" in msg or "rate_limit" in msg.lower():
                reply = (
                    f"[Token limit hit — try /top {max(4, top_k - 4)} to inject fewer papers, "
                    f"or /clear to reset history.]\n\nOriginal error: {exc}"
                )
            else:
                reply = f"[Error calling Groq API: {exc}]"

        # Store plain query (not the bloated context) in history to save tokens
        history[-1] = {"role": "user", "content": user_input}
        history.append({"role": "assistant", "content": reply})
        print(f"\nAssistant › {reply}\n")


# ── Entry-point ───────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Chat with your Notion paper database.")
    parser.add_argument(
        "--top", type=int, default=DEFAULT_TOP_K,
        help=f"Papers to inject per query (default: {DEFAULT_TOP_K})",
    )
    args = parser.parse_args()

    print("Loading papers from Notion…")
    papers = fetch_all_papers()

    if not papers:
        print("No papers found in the database. Add some first!")
        sys.exit(1)

    print(f"Loaded {len(papers)} papers.\n")
    chat(papers, top_k=args.top)


if __name__ == "__main__":
    main()
