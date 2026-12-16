"""One-time cleanup: split kit canonicals whose offers are different color variants.

A grey and a white chair are physically separate SKUs, so the match key now
carries the normalized color. Canonicals created before that change merged those
variants; this script re-derives each offer's key and moves non-primary color
groups into their own canonical.
"""
import json
import os
import sys
from collections import defaultdict

import psycopg

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from normalizer.normalize import (  # noqa: E402
    COLOR_SENSITIVE_CATS,
    _refresh_canonical_stats,
    extract_match_key,
    extract_specs,
    guess_category,
    normalize_model,
)

DSN = os.getenv("DATABASE_URL", "postgresql://pricelo:pricelo@127.0.0.1:5432/pricelo")


def main():
    dry = "--dry-run" in sys.argv
    conn = psycopg.connect(DSN, autocommit=True)
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT c.id, c.category, c.brand, c.specs, o.id, o.title_raw, o.image_url
            FROM canonical_products c
            JOIN offers o ON o.canonical_id = c.id AND o.is_active
            WHERE c.category = ANY(%s)
            ORDER BY c.id
            """,
            (list(COLOR_SENSITIVE_CATS),),
        )
        rows = cur.fetchall()

        by_canon = defaultdict(list)
        for cid, cat, cbrand, cspecs, oid, title, img in rows:
            key = extract_match_key(cat, title or "")
            by_canon[cid].append((key, cid, cat, cbrand, oid, title, img, cspecs))

        splits = 0
        affected = set()
        for cid, offers in by_canon.items():
            groups = defaultdict(list)
            for o in offers:
                groups[o[0]].append(o)
            if len(groups) <= 1:
                continue
            primary_key = max(groups, key=lambda k: len(groups[k]))
            for key, grp in groups.items():
                if key == primary_key:
                    continue
                first = grp[0]
                title = first[5] or ""
                category = first[2]
                brand = first[3]
                model = normalize_model(title)
                sr = first[7]
                if isinstance(sr, str):
                    try:
                        sr = json.loads(sr)
                    except (ValueError, TypeError):
                        sr = {}
                specs = extract_specs(title, category,
                                      specs_raw=sr if isinstance(sr, dict) else None)
                if dry:
                    print(f"[dry] split | {category} | key={key!r:30s} | "
                          f"{len(grp)} offers | {title[:55]}")
                    continue
                cur.execute(
                    """INSERT INTO canonical_products
                       (category, brand, model_norm, title_display, specs, image_url)
                       VALUES (%s,%s,%s,%s,%s,%s) RETURNING id""",
                    (category, brand, model, title[:300], json.dumps(specs), first[6]),
                )
                new_id = cur.fetchone()[0]
                oids = [o[4] for o in grp]
                cur.execute(
                    "UPDATE offers SET canonical_id=%s WHERE id = ANY(%s)",
                    (new_id, oids),
                )
                affected.add(cid)
                affected.add(new_id)
                splits += 1

        if not dry:
            _refresh_canonical_stats(cur, affected)
        conn.close()
        print(f"{'[dry] ' if dry else ''}split: {splits} color groups moved to new canonicals")


if __name__ == "__main__":
    main()