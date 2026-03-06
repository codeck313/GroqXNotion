# ============================================================
#  main.py — Pipeline: fetch unprocessed papers → enrich → write back
# ============================================================

import time

from config       import DATABASE_ID, DRY_RUN
from metadata     import get_paper_metadata, extract_arxiv_id
from notion_utils import (
    get_data_source_id,
    get_all_property_options,
    fetch_unprocessed_pages,
    parse_page_basics,
    update_page_properties,
    append_colored_blocks,
)
from ai_utils import generate_personalized_summary


def run_pipeline() -> None:
    print(f"Checking database {DATABASE_ID}  (Dry Run: {DRY_RUN})\n" + "=" * 50)

    data_source_id = get_data_source_id(DATABASE_ID)
    category_prop_name, category_options, published_at_prop_name, published_at_options = (
        get_all_property_options()
    )

    pages = fetch_unprocessed_pages(data_source_id)
    print(f"Found {len(pages)} papers to process.\n" + "-" * 50)

    for page in pages:
        page_id, title, url = parse_page_basics(page)
        print(f"\n>> Processing: {title}")

        paper_data = get_paper_metadata(title, url)
        if not paper_data:
            print("  [-] Metadata lookup failed — skipping.")
            continue

        print(f"  [debug] Venue:    {paper_data.get('venue')}")
        print(f"  [debug] Abstract: {str(paper_data.get('abstract'))[:100] if paper_data.get('abstract') else 'NONE'}")
        print(f"  [debug] Authors:  {paper_data.get('authors')}")

        if not paper_data.get("abstract"):
            print("  [!] Abstract still None after all fallbacks — skipping.")
            continue

        authors   = ", ".join(a["name"] for a in paper_data.get("authors", [])[:5])
        venue_raw = f"{paper_data.get('venue', 'Preprint')} ({paper_data.get('year', 'N/A')})"

        ext_ids   = paper_data.get("externalIds", {})
        final_url = f"https://arxiv.org/abs/{ext_ids['ArXiv']}" if "ArXiv" in ext_ids else url

        ai_data = generate_personalized_summary(
            title,
            paper_data.get("abstract"),
            venue_raw,
            category_options,
            published_at_options,
        )
        if not ai_data:
            print("  [-] AI generation failed — skipping.")
            continue

        if DRY_RUN:
            print(f"   [DRY RUN] Authors:      {authors}")
            print(f"   [DRY RUN] Venue raw:    {venue_raw}")
            is_new = ai_data.get("published_at_is_new", False)
            print(f"   [DRY RUN] Published At: {ai_data.get('published_at')} {'[NEW]' if is_new else '[existing]'}")
            print(f"   [DRY RUN] Summary:      {ai_data['summary'][:100]}…")
            print(f"   [DRY RUN] Categories:   {ai_data.get('categories', [])}")
            print(f"   [DRY RUN] Design choices: {ai_data['design_choices']}")
            print(f"   [DRY RUN] Questions:    {ai_data['questions']}")
        else:
            update_page_properties(
                page_id               = page_id,
                authors               = authors,
                venue_raw             = venue_raw,
                summary               = ai_data["summary"],
                final_url             = final_url,
                category_prop_name    = category_prop_name,
                categories            = ai_data.get("categories", []),
                published_at_prop_name= published_at_prop_name,
                published_at          = ai_data.get("published_at"),
                published_at_is_new   = ai_data.get("published_at_is_new", False),
            )
            append_colored_blocks(page_id, ai_data)
            print("   [+] Updated successfully.")

        time.sleep(1)


if __name__ == "__main__":
    run_pipeline()
