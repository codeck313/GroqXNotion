# ============================================================
#  metadata.py — Fetch paper metadata from arXiv / OpenReview / OpenAlex
# ============================================================

import re
import time
import datetime
import requests

from config import RETRIES, BACKOFF


# ── Helpers ───────────────────────────────────────────────────────────────

def extract_arxiv_id(url: str | None) -> str | None:
    if not url:
        return None
    match = re.search(r'arxiv\.org/(?:abs|pdf|html)/(\d+\.\d+)(?:v\d+)?', url)
    return match.group(1) if match else None


def extract_openreview_id(url: str | None) -> str | None:
    """Handle https://openreview.net/forum?id=XXXX and /pdf?id=XXXX"""
    if not url:
        return None
    match = re.search(r'openreview\.net/(?:forum|pdf)\?id=([\w\-]+)', url)
    return match.group(1) if match else None


def safe_get(endpoint: str, params: dict | None = None) -> requests.Response | None:
    for attempt in range(RETRIES):
        try:
            response = requests.get(endpoint, params=params, timeout=15)
        except requests.RequestException as exc:
            print(f"  [!] Request error: {exc}")
            return None

        if response.status_code == 200:
            return response
        if response.status_code == 429:
            wait = BACKOFF * (2 ** attempt)
            print(f"  [!] Rate limited — waiting {wait}s (retry {attempt+1}/{RETRIES})…")
            time.sleep(wait)
        else:
            print(f"  [!] HTTP {response.status_code} for {endpoint}")
            return None

    print(f"  [!] Failed after {RETRIES} retries.")
    return None


def reconstruct_abstract(inverted_index: dict | None) -> str | None:
    """OpenAlex stores abstracts as {word: [positions]} — reassemble to plain text."""
    if not inverted_index:
        return None
    words: dict[int, str] = {}
    for word, positions in inverted_index.items():
        for pos in positions:
            words[pos] = word
    return " ".join(words[i] for i in sorted(words))


# ── arXiv ─────────────────────────────────────────────────────────────────

def get_arxiv_abstract(arxiv_id: str | None) -> str | None:
    if not arxiv_id:
        return None

    # Method 1 — XML API (most reliable)
    resp = safe_get(
        "http://export.arxiv.org/api/query",
        params={"id_list": arxiv_id, "max_results": 1}
    )
    if resp:
        match = re.search(r'<summary>(.*?)</summary>', resp.text, re.DOTALL)
        if match:
            abstract = re.sub(r'\s+', ' ', match.group(1)).strip()
            if len(abstract) > 50:
                print("  [i] Got abstract from arXiv XML API")
                return abstract

    # Method 2 — scrape abs page
    resp = safe_get(f"https://arxiv.org/abs/{arxiv_id}")
    if not resp:
        return None

    match = re.search(
        r'<blockquote class="abstract mathjax">\s*<span class="descriptor">Abstract:</span>\s*(.*?)</blockquote>',
        resp.text, re.DOTALL
    )
    if match:
        print("  [i] Got abstract from arXiv HTML scrape")
        return re.sub(r'\s+', ' ', match.group(1)).strip()

    match = re.search(r'<meta name="citation_abstract"\s+content="(.*?)"', resp.text, re.DOTALL)
    if match:
        print("  [i] Got abstract from arXiv meta tag")
        return re.sub(r'\s+', ' ', match.group(1)).strip()

    print(f"  [!] Could not extract abstract for arXiv:{arxiv_id}")
    return None


def get_arxiv_venue(arxiv_id: str | None) -> str | None:
    if not arxiv_id:
        return None
    resp = safe_get(
        "http://export.arxiv.org/api/query",
        params={"id_list": arxiv_id, "max_results": 1}
    )
    if not resp:
        return None
    match = re.search(r'<arxiv:journal_ref>(.*?)</arxiv:journal_ref>', resp.text)
    if match:
        journal_ref = match.group(1).strip()
        print(f"  [i] arXiv journal_ref: {journal_ref}")
        return journal_ref
    return None


# ── OpenReview ────────────────────────────────────────────────────────────

def get_openreview_metadata(openreview_id: str | None) -> dict | None:
    if not openreview_id:
        return None

    resp = safe_get("https://api2.openreview.net/notes", params={"id": openreview_id})
    if not resp:
        resp = safe_get("https://api.openreview.net/notes", params={"id": openreview_id})
    if not resp:
        return None

    notes = resp.json().get("notes", [])
    if not notes:
        print(f"  [!] OpenReview: no note found for id={openreview_id}")
        return None

    note    = notes[0]
    content = note.get("content", {})

    def field(key):
        val = content.get(key, "")
        return val.get("value", "") if isinstance(val, dict) else val

    authors_raw = field("authors") or field("author") or []
    if isinstance(authors_raw, str):
        authors_raw = [a.strip() for a in authors_raw.split(",")]
    authors = [{"name": a} for a in authors_raw[:5]]

    venue = field("venue") or field("venueid") or ""
    if not venue:
        invitation = note.get("invitation", "") or ""
        m = re.search(r'([A-Z]+)\.cc/(\d{4})', invitation)
        venue = f"{m.group(1)} {m.group(2)}" if m else "OpenReview"

    year_raw = field("year") or note.get("cdate") or note.get("mdate")
    year = None
    if isinstance(year_raw, int) and year_raw > 3000:
        year = datetime.datetime.fromtimestamp(year_raw / 1000).year
    elif isinstance(year_raw, (int, str)):
        try:
            year = int(str(year_raw)[:4])
        except ValueError:
            year = None

    print(f"  [i] Got metadata from OpenReview API: '{field('title')}'")
    return {
        "title":       field("title") or None,
        "authors":     authors,
        "venue":       venue,
        "year":        year,
        "abstract":    field("abstract") or None,
        "externalIds": {"OpenReview": openreview_id},
    }


# ── OpenAlex ──────────────────────────────────────────────────────────────

def _parse_openalex(work: dict, fallback_arxiv_id: str | None = None) -> dict:
    authors = [
        a["author"]["display_name"]
        for a in work.get("authorships", [])[:5]
        if a.get("author")
    ]

    arxiv_id = None
    for loc in work.get("locations", []):
        src = loc.get("landing_page_url") or ""
        if "arxiv.org" in src:
            arxiv_id = extract_arxiv_id(src)
            break

    if not arxiv_id and fallback_arxiv_id:
        arxiv_id = fallback_arxiv_id
        print(f"  [i] Using fallback arXiv ID from Notion URL: {arxiv_id}")

    primary_location = work.get("primary_location") or {}
    source           = primary_location.get("source") or {}
    venue            = source.get("display_name") or "Preprint"

    if venue == "Preprint" and arxiv_id:
        arxiv_venue = get_arxiv_venue(arxiv_id)
        if arxiv_venue:
            venue = arxiv_venue

    abstract = reconstruct_abstract(work.get("abstract_inverted_index"))
    if not abstract and arxiv_id:
        print("  [i] OpenAlex abstract missing — fetching from arXiv…")
        abstract = get_arxiv_abstract(arxiv_id)

    return {
        "title":       work.get("display_name"),
        "authors":     [{"name": a} for a in authors],
        "venue":       venue,
        "year":        work.get("publication_year"),
        "abstract":    abstract,
        "externalIds": {"ArXiv": arxiv_id} if arxiv_id else {},
    }


# ── Public entry-point ────────────────────────────────────────────────────

def get_paper_metadata(title: str, url: str) -> dict | None:
    base_api      = "https://api.openalex.org/works"
    arxiv_id      = extract_arxiv_id(url)
    openreview_id = extract_openreview_id(url)

    # OpenReview shortcut
    openreview_meta = None
    if openreview_id:
        print("  [i] Detected OpenReview URL — querying OpenReview API…")
        openreview_meta = get_openreview_metadata(openreview_id)
        if openreview_meta and openreview_meta.get("abstract"):
            return openreview_meta

    # arXiv ID lookup via OpenAlex
    if arxiv_id:
        resp = safe_get(base_api, params={
            "filter":  f"locations.landing_page_url:https://arxiv.org/abs/{arxiv_id}",
            "mailto":  "ektaray0l02@gmail.com",
        })
        if resp:
            results = resp.json().get("results", [])
            if results:
                return _parse_openalex(results[0], fallback_arxiv_id=arxiv_id)

    # Title search fallback
    if title and title != "Untitled":
        resp = safe_get(base_api, params={
            "search":   title,
            "per_page": 1,
            "mailto":   "ektaray0l02@gmail.com",
        })
        if resp:
            results = resp.json().get("results", [])
            if results:
                return _parse_openalex(results[0], fallback_arxiv_id=arxiv_id)

    # Direct arXiv scrape
    if arxiv_id:
        print("  [i] OpenAlex failed — falling back to direct arXiv scrape…")
        return {
            "title":       title,
            "authors":     [],
            "venue":       get_arxiv_venue(arxiv_id) or "Preprint",
            "year":        None,
            "abstract":    get_arxiv_abstract(arxiv_id),
            "externalIds": {"ArXiv": arxiv_id},
        }

    if openreview_meta:
        print("  [i] Returning partial OpenReview metadata (abstract may be missing)…")
        return openreview_meta

    return None
