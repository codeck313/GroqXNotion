# ============================================================
#  notion_utils.py — All Notion interactions
# ============================================================

import requests
from notion_client import Client

from config import NOTION_TOKEN, DATABASE_ID

notion = Client(auth=NOTION_TOKEN)


# ── Database introspection ────────────────────────────────────────────────

def get_all_property_options() -> tuple[str | None, list, str | None, list]:
    """
    Returns (category_prop_name, category_options, published_at_prop_name, published_at_options).
    """
    headers = {
        "Authorization":  f"Bearer {NOTION_TOKEN}",
        "Notion-Version": "2022-06-28",
    }
    db_info    = requests.get(
        f"https://api.notion.com/v1/databases/{DATABASE_ID}", headers=headers
    ).json()
    properties = db_info.get("properties", {})

    category_prop_name,    category_options     = None, []
    published_at_prop_name, published_at_options = None, []

    for prop_name, prop_data in properties.items():
        if prop_data.get("type") == "multi_select" and prop_name.lower() == "categories":
            category_options   = [o["name"] for o in prop_data["multi_select"].get("options", [])]
            category_prop_name = prop_name
            print(f"  [i] Categories: {category_options}")

        if prop_data.get("type") == "select" and prop_name.lower() == "published at":
            published_at_options    = [o["name"] for o in prop_data["select"].get("options", [])]
            published_at_prop_name  = prop_name
            print(f"  [i] Published at: {published_at_options}")

    return category_prop_name, category_options, published_at_prop_name, published_at_options


def get_data_source_id(database_id: str) -> str:
    db_info      = notion.databases.retrieve(database_id=database_id)
    data_sources = db_info.get("data_sources", [])
    if not data_sources:
        raise RuntimeError("No data sources found in this database.")
    print("Available data sources:")
    for ds in data_sources:
        print(f"  Name: '{ds['name']}' | data_source_id: {ds['id']}")
    return data_sources[0]["id"]


# ── Reading papers ────────────────────────────────────────────────────────

def fetch_unprocessed_pages(data_source_id: str) -> list[dict]:
    """Return pages that have no 'Key findings' text yet."""
    # NOTE: _query_database is defined below; Python resolves it at call time, not definition time.
    response = _query_database({
        "filter":    {"property": "Key findings", "rich_text": {"is_empty": True}},
        "page_size": 100,
    })
    return response.get("results", [])


def _query_database(payload: dict) -> dict:
    """Raw POST to the Notion databases/{id}/query endpoint (works across all client versions)."""
    headers = {
        "Authorization":  f"Bearer {NOTION_TOKEN}",
        "Notion-Version": "2022-06-28",
        "Content-Type":   "application/json",
    }
    resp = requests.post(
        f"https://api.notion.com/v1/databases/{DATABASE_ID}/query",
        headers=headers,
        json=payload,
    )
    resp.raise_for_status()
    return resp.json()


def fetch_all_papers() -> list[dict]:
    """
    Return ALL pages from the database with their key properties.
    Used by the chat module.
    Returns a list of dicts:
        {title, url, authors, key_findings, publication_date, categories}
    """
    papers  = []
    cursor  = None

    while True:
        payload: dict = {"page_size": 100}
        if cursor:
            payload["start_cursor"] = cursor

        response = _query_database(payload)
        for page in response.get("results", []):
            props = page.get("properties", {})

            def rich(key: str) -> str:
                items = props.get(key, {}).get("rich_text", [])
                return items[0]["plain_text"] if items else ""

            title_items = props.get("Name", {}).get("title", [])
            title       = title_items[0]["plain_text"] if title_items else "Untitled"

            categories = [
                opt["name"]
                for opt in props.get("Categories", {}).get("multi_select", [])
            ]
            published_at = (props.get("Published at") or {}).get("select") or {}

            papers.append({
                "title":            title,
                "url":              props.get("Link", {}).get("url") or "",
                "authors":          rich("Author"),
                "key_findings":     rich("Key findings"),
                "publication_date": rich("Publication Date"),
                "categories":       categories,
                "published_at":     published_at.get("name", ""),
            })

        if not response.get("has_more"):
            break
        cursor = response.get("next_cursor")

    return papers


def parse_page_basics(page: dict) -> tuple[str, str, str]:
    """Extract (page_id, title, url) from a raw Notion page object."""
    page_id     = page["id"]
    props       = page["properties"]
    title_items = props.get("Name", {}).get("title", [])
    title       = title_items[0]["plain_text"] if title_items else "Untitled"
    url         = props.get("Link", {}).get("url") or ""
    return page_id, title, url


# ── Writing ───────────────────────────────────────────────────────────────

def update_page_properties(
    page_id:               str,
    authors:               str,
    venue_raw:             str,
    summary:               str,
    final_url:             str,
    category_prop_name:    str | None,
    categories:            list[str],
    published_at_prop_name: str | None,
    published_at:          str | None,
    published_at_is_new:   bool,
) -> None:
    properties_update: dict = {
        "Author":           {"rich_text": [{"text": {"content": authors}}]},
        "Publication Date": {"rich_text": [{"text": {"content": venue_raw}}]},
        "Key findings":     {"rich_text": [{"text": {"content": summary}}]},
        "Link":             {"url": final_url},
    }

    if category_prop_name and categories:
        properties_update[category_prop_name] = {
            "multi_select": [{"name": c} for c in categories]
        }
        print(f"   [i] Categories: {categories}")

    if published_at_prop_name and published_at:
        properties_update[published_at_prop_name] = {"select": {"name": published_at}}
        print(f"   [i] Published At: {published_at} {'[NEW]' if published_at_is_new else ''}")

    notion.pages.update(page_id=page_id, properties=properties_update)


def append_colored_blocks(page_id: str, ai_data: dict) -> None:
    """Append design-choices and questions as styled blocks to a Notion page."""
    blocks = [
        {
            "object": "block",
            "type":   "heading_3",
            "heading_3": {
                "rich_text": [
                    {"type": "text", "text": {"content": "Cool Design Choices"},
                     "annotations": {"bold": True}}
                ]
            },
        }
    ]

    for choice in ai_data.get("design_choices", []):
        blocks.append({
            "object": "block",
            "type":   "bulleted_list_item",
            "bulleted_list_item": {
                "rich_text": [{"type": "text", "text": {"content": choice}}]
            },
        })

    blocks.append({
        "object": "block",
        "type":   "heading_3",
        "heading_3": {
            "rich_text": [
                {"type": "text", "text": {"content": "Questions to Ponder"},
                 "annotations": {"color": "purple", "bold": True}}
            ]
        },
    })

    for question in ai_data.get("questions", []):
        blocks.append({
            "object": "block",
            "type":   "bulleted_list_item",
            "bulleted_list_item": {
                "rich_text": [
                    {"type": "text", "text": {"content": question},
                     "annotations": {"color": "purple"}}
                ]
            },
        })

    notion.blocks.children.append(block_id=page_id, children=blocks)
