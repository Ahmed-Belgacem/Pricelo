"""Repair megapc offers whose brand was cleared by the 2026-09-09 diff-crawl bug.

Re-fetches detail pages for megapc active offers with empty brand and restores
brand + (if missing) reference from the __NEXT_DATA__ blob.

Usage:
    python repair_megapc_brand.py
"""
import json
import os
import re
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(__file__))
from pricelo_scraper.utils import parse_price_tnd  # noqa: E402

import psycopg  # noqa: E402

DSN = os.getenv("DATABASE_URL", "postgresql://pricelo:pricelo@127.0.0.1:5432/pricelo")
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
    "Accept-Language": "fr-FR,fr;q=0.9",
}
NEXT_RE = re.compile(
    r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', re.S)


def fetch_detail(url: str):
    """Return (brand, sku) from the product SSR page, or (None, None)."""
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        html = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")
    except Exception as e:
        print(f"    [err] {e}")
        return None, None
    m = NEXT_RE.search(html)
    if not m:
        return None, None
    try:
        nd = json.loads(m.group(1))
        prod = nd.get("props", {}).get("pageProps", {}).get("product", {}) or {}
        marque = prod.get("marque") or {}
        brand = str(marque.get("titre", "")) if isinstance(marque, dict) else ""
        sku = str(prod.get("sku", "") or "")
        return brand, sku
    except (ValueError, AttributeError):
        return None, None


def main():
    conn = psycopg.connect(DSN, autocommit=True)
    cur = conn.cursor()
    cur.execute(
        "SELECT o.id, o.url FROM offers o "
        "JOIN stores s ON s.id=o.store_id "
        "WHERE s.slug='megapc' AND o.is_active AND o.brand='' ORDER BY o.id"
    )
    rows = cur.fetchall()
    print(f"{len(rows)} megapc offers with empty brand")
    fixed_brand = fixed_sku = fetch_errors = 0
    for i, (offer_id, url) in enumerate(rows, 1):
        brand, sku = fetch_detail(url)
        if brand:
            cur.execute("UPDATE offers SET brand=%s WHERE id=%s", (brand, offer_id))
            fixed_brand += 1
        if sku and not (cur.rowcount or True):
            pass
        if sku:
            cur.execute(
                "UPDATE offers SET specs_raw = specs_raw || %s WHERE id=%s "
                "AND NOT specs_raw ? 'reference'",
                (json.dumps({"reference": sku}), offer_id),
            )
            fixed_sku += cur.rowcount
        else:
            fetch_errors += 1
        if i % 25 == 0:
            print(f"  progress {i}/{len(rows)}")
        time.sleep(0.3)
    print(f"\nDone: brand fixed {fixed_brand}/{len(rows)}, "
          f"reference filled {fixed_sku}, unparseable {fetch_errors}")
    conn.close()


if __name__ == "__main__":
    main()