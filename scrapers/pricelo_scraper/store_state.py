"""Read-only DB snapshot of a store's active offers, for incremental spiders.

Diff spiders enumerate the store's full online catalogue cheaply (catalog API
or listing pages) and compare it against the offers we already hold instead of
re-fetching every detail page. This helper gives the spider the authoritative
"what do we already know per URL" view.

The spider only READS via this module. All writes (upserts, events, last-seen,
removal) stay in the Postgres pipeline, which owns canonical/event consistency.
"""
import os

import psycopg

DSN = os.getenv("DATABASE_URL", "postgresql://pricelo:pricelo@127.0.0.1:5432/pricelo")

_SNAPSHOT_SQL = """
    SELECT url, id, price_tnd, stock_status, title_raw, specs_raw, brand
    FROM offers WHERE store_id=%s AND is_active
"""


class StoreState:
    """In-memory map url -> snapshot of a store's active offers."""

    def __init__(self, store_slug, conn=None):
        self.slug = store_slug
        self.store_id = None
        self._conn = conn or psycopg.connect(DSN, autocommit=True)
        self.urls = {}

    def load(self):
        cur = self._conn.cursor()
        cur.execute("SELECT id FROM stores WHERE slug=%s", (self.slug,))
        row = cur.fetchone()
        if not row:
            raise RuntimeError(f"unknown store slug {self.slug!r}")
        self.store_id = row[0]
        cur.execute(_SNAPSHOT_SQL, (self.store_id,))
        self.urls = {
            r[0]: {
                "id": r[1],
                "price_tnd": r[2],
                "stock_status": r[3],
                "title_raw": r[4] or "",
                "reference": (r[5] or {}).get("reference") if r[5] else None,
                "brand": r[6] or "",
            }
            for r in cur.fetchall()
        }
        return self

    def exists(self, url):
        return url in self.urls

    def snapshot(self, url):
        return self.urls.get(url)

    def close(self):
        try:
            self._conn.close()
        except Exception:
            pass