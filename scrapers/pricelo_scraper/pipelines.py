"""Postgres pipeline: upsert offers, append price_history on change, emit events.

Events: added | price_drop | price_up | edited | back_in_stock | out_of_stock.
Removal (added→gone) is handled at spider close: offers from this store not
seen for STALE_HOURS are marked inactive + `removed` event.
"""
import os
from datetime import datetime, timezone

import psycopg

STALE_HOURS = int(os.getenv("OFFER_STALE_HOURS", "6"))
# Removal grace for incremental-diff spiders: an offer must be absent from the
# store's catalogue for this long before we mark it removed.
CRAWL_GRACE_HOURS = int(os.getenv("CRAWL_GRACE_HOURS", "3"))


class PostgresPipeline:
    def open_spider(self, spider):
        self.dsn = os.getenv("DATABASE_URL", "postgresql://pricelo:pricelo@127.0.0.1:5432/pricelo")
        self.conn = psycopg.connect(self.dsn, autocommit=True)
        self.seen_urls = set()
        self.catalog_urls = set()  # full live set seen by incremental spiders
        self.incremental = bool(getattr(spider, "incremental_diff", False))
        self.store_id_cache = {}

    def close_spider(self, spider):
        try:
            if self.incremental:
                self._cull_and_touch(spider)
            else:
                self._mark_stale_removed(spider)
        finally:
            self.conn.close()

    # -- helpers ------------------------------------------------------
    def _store_id(self, slug):
        if slug not in self.store_id_cache:
            with self.conn.cursor() as cur:
                cur.execute("SELECT id FROM stores WHERE slug=%s", (slug,))
                row = cur.fetchone()
                if not row:
                    cur.execute(
                        "INSERT INTO stores (slug, name, base_url) VALUES (%s,%s,%s) RETURNING id",
                        (slug, slug.title(), ""),
                    )
                    row = cur.fetchone()
                self.store_id_cache[slug] = row[0]
        return self.store_id_cache[slug]

    def _emit(self, cur, offer_id, etype, diff):
        cur.execute(
            "INSERT INTO events (offer_id, type, diff) VALUES (%s,%s,%s)",
            (offer_id, etype, __import__("json").dumps(diff, default=str)),
        )

    def _refresh_canonical(self, cur, canonical_id):
        """Recalculate min_price_tnd + offers_count for a canonical product."""
        if not canonical_id:
            return
        cur.execute(
            """UPDATE canonical_products SET
                 min_price_tnd = (SELECT MIN(price_tnd) FROM offers
                                  WHERE canonical_id = %s AND is_active AND price_tnd > 0),
                 offers_count  = (SELECT COUNT(*)       FROM offers
                                  WHERE canonical_id = %s AND is_active),
                 updated_at    = now()
               WHERE id = %s""",
            (canonical_id, canonical_id, canonical_id),
        )

    # -- main ---------------------------------------------------------
    def process_item(self, item, spider):
        url = item["url"]
        self.seen_urls.add(url)
        # Incremental sighting: catalogue sees it again, nothing changed.
        if item.get("_catalog_only"):
            self.catalog_urls.add(url)
            if item.get("_offer_id"):
                now = datetime.now(timezone.utc)
                with self.conn.cursor() as cur:
                    cur.execute(
                        "UPDATE offers SET last_seen_at=%s WHERE id=%s AND is_active",
                        (now, item["_offer_id"]),
                    )
            return item

        self.catalog_urls.add(url)
        store_id = self._store_id(item["store_slug"])
        price = item.get("price_tnd")
        old_price = item.get("old_price_tnd")
        stock = item.get("stock_status") or "unknown"
        now = datetime.now(timezone.utc)

        import json as _json
        specs_raw = _json.dumps({"reference": item["reference"]}, default=str) if item.get("reference") else "{}"

        with self.conn.cursor() as cur:
            cur.execute(
                """SELECT id, price_tnd, stock_status, title_raw, is_active, canonical_id
                   FROM offers WHERE url=%s""",
                (url,),
            )
            row = cur.fetchone()
            if row is None:
                cur.execute(
                    """INSERT INTO offers
                       (store_id, url, title_raw, brand, price_tnd, old_price_tnd,
                        stock_status, image_url, specs_raw, last_seen_at, is_active)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,TRUE)
                       RETURNING id""",
                    (store_id, url, item.get("title_raw") or "", item.get("brand") or "",
                     price, old_price, stock, item.get("image_url"), specs_raw, now),
                )
                offer_id = cur.fetchone()[0]
                cur.execute(
                    "INSERT INTO price_history (offer_id, price_tnd, old_price_tnd, stock_status, scraped_at)"
                    " VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                    (offer_id, price, old_price, stock, now),
                )
                self._emit(cur, offer_id, "added",
                           {"price": price, "stock": stock, "title": item.get("title_raw")})
                return item

            offer_id, prev_price, prev_stock, prev_title, was_active, canon_id = row
            changed_price = (prev_price != price) and not (
                prev_price is not None and price is not None and float(prev_price) == float(price))
            changed_stock = prev_stock != stock
            changed_title = (prev_title or "") != (item.get("title_raw") or "")

            # Upsert reference into specs_raw without clobbering existing specs
            if item.get("reference"):
                cur.execute(
                    "UPDATE offers SET specs_raw = specs_raw || %s WHERE id = %s AND NOT specs_raw ? 'reference'",
                    (specs_raw, offer_id),
                )

            cur.execute(
                """UPDATE offers SET title_raw=%s, brand=%s, price_tnd=%s, old_price_tnd=%s,
                          stock_status=%s, image_url=COALESCE(%s, image_url),
                          last_seen_at=%s, is_active=TRUE WHERE id=%s""",
                (item.get("title_raw") or "", item.get("brand") or "", price, old_price,
                 stock, item.get("image_url"), now, offer_id),
            )
            if changed_price or changed_stock or changed_title or not was_active:
                cur.execute(
                    "INSERT INTO price_history (offer_id, price_tnd, old_price_tnd, stock_status, scraped_at)"
                    " VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                    (offer_id, price, old_price, stock, now),
                )
                if not was_active:
                    self._emit(cur, offer_id, "added", {"price": price, "stock": stock})
                elif changed_stock and prev_stock in ("out", "unknown") and stock == "in":
                    self._emit(cur, offer_id, "back_in_stock",
                               {"old_stock": prev_stock, "price": price})
                elif changed_stock and stock == "out" and prev_stock == "in":
                    self._emit(cur, offer_id, "out_of_stock", {"price": price})
                elif changed_price and prev_price is not None and price is not None:
                    try:
                        if float(price) < float(prev_price):
                            self._emit(cur, offer_id, "price_drop",
                                       {"old_price": float(prev_price), "new_price": float(price)})
                        else:
                            self._emit(cur, offer_id, "price_up",
                                       {"old_price": float(prev_price), "new_price": float(price)})
                    except (TypeError, ValueError):
                        self._emit(cur, offer_id, "edited", {"title_changed": changed_title})
                elif changed_title:
                    self._emit(cur, offer_id, "edited",
                               {"old_title": prev_title, "new_title": item.get("title_raw")})
            # Denormalize: refresh canonical product stats when price or active state changes
            if changed_price or changed_stock or not was_active:
                self._refresh_canonical(cur, canon_id)
        return item

    def _mark_stale_removed(self, spider):
        slug = getattr(spider, "name", None)
        if not slug or not self.seen_urls:
            return
        store_id = self._store_id(slug)
        with self.conn.cursor() as cur:
            cur.execute(
                f"""UPDATE offers SET is_active=FALSE
                    WHERE store_id=%s AND is_active=TRUE
                      AND last_seen_at < now() - make_interval(hours => {STALE_HOURS})
                    RETURNING id, canonical_id""",
                (store_id,),
            )
            for (offer_id, canonical_id) in cur.fetchall():
                self._emit(cur, offer_id, "removed", {"store": slug})
                self._refresh_canonical(cur, canonical_id)

    def _cull_and_touch(self, spider):
        """Incremental pass: the catalogue seen this pass is the live set.

        Offers of this store that are active but absent from the catalogue for
        longer than CRAWL_GRACE_HOURS are marked removed (event + stats refresh
        exactly like the stale-removal path).
        """
        slug = getattr(spider, "name", None)
        if not slug or not self.catalog_urls:
            return
        store_id = self._store_id(slug)
        with self.conn.cursor() as cur:
            cur.execute(
                f"""UPDATE offers SET is_active=FALSE
                    WHERE store_id=%s AND is_active=TRUE
                      AND NOT (url = ANY(%s))
                      AND last_seen_at < now() - make_interval(hours => {CRAWL_GRACE_HOURS})
                    RETURNING id, canonical_id""",
                (store_id, list(self.catalog_urls)),
            )
            for (offer_id, canonical_id) in cur.fetchall():
                self._emit(cur, offer_id, "removed", {"store": slug})
                self._refresh_canonical(cur, canonical_id)
