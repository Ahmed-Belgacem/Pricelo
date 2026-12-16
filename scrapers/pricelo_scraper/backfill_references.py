"""Backfill offer URLs with reference codes from product pages.

Visits every tunisianet (and optionally other) offer that has no
specs_raw->>'reference' yet, extracts the PrestaShop reference,
and updates the DB row. Safe to re-run: only touches rows missing reference.

Usage:
    python backfill_references.py          # tunisianet only
    python backfill_references.py all      # all stores with reference selector
"""
import json, os, re, sys, time, urllib.request, html as htmlmod

import psycopg

DSN = os.getenv("DATABASE_URL", "postgresql://pricelo:pricelo@127.0.0.1:5432/pricelo")
# CSS selectors for reference per store (PrestaShop ones have .product-reference)
STORES = ["tunisianet"]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/139.0 Safari/537.36"
    )
}
DELAY = 0.5  # seconds between requests


def extract_reference(html_text: str) -> str | None:
    """Extract PrestaShop reference from product page HTML."""
    # Primary: .product-reference span[itemprop=sku] h2 or span text
    m = re.search(
        r'class="product-reference"[^>]*>.*?itemprop="sku"[^>]*>\s*(?:<h2>)?\s*([A-Z0-9][^<]+)',
        html_text, re.S,
    )
    if m:
        return m.group(1).strip()
    # Fallback: JSON in page source
    m = re.search(r'"reference"\s*:\s*"([A-Z0-9][^"]+)"', html_text)
    if m:
        return m.group(1).strip()
    return None


def fetch_ref(url: str) -> str | None:
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        resp = urllib.request.urlopen(req, timeout=20)
        html = resp.read().decode("utf-8", "replace")
        return extract_reference(html)
    except Exception as e:
        print(f"  [err] {e}")
        return None


def main():
    do_all = len(sys.argv) > 1 and sys.argv[1] == "all"

    conn = psycopg.connect(DSN, autocommit=True)
    cur = conn.cursor()
    query = """
        SELECT o.id, o.url
        FROM offers o
        JOIN stores s ON s.id = o.store_id
        WHERE s.slug = ANY(%s)
          AND o.is_active
          AND NOT o.specs_raw ? 'reference'
        ORDER BY o.id
    """
    cur.execute(query, (STORES,))
    rows = cur.fetchall()
    total = len(rows)
    print(f"{total} offers missing reference across {STORES}")

    updated = 0
    for i, (offer_id, url) in enumerate(rows, 1):
        print(f"[{i}/{total}] {url[:90]}...", end=" ", flush=True)
        ref = fetch_ref(url)
        if ref:
            cur.execute(
                "UPDATE offers SET specs_raw = specs_raw || %s WHERE id = %s",
                (json.dumps({"reference": ref}), offer_id),
            )
            updated += 1
            print(f"OK -> {ref}")
        else:
            print("no ref found")
        time.sleep(DELAY)

    print(f"\nDone: {updated}/{total} updated with reference.")
    conn.close()


if __name__ == "__main__":
    main()
