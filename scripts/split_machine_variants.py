"""One-time cleanup: split machine canonicals that absorbed distinct SKUs.

Old config-based matching merged machines by cpu|gpu|ram alone, so different
store-local SKUs collapsed into one canonical:
  - "Gamer LITE / Ryzen 5 5500GT / 16 Go" (8+ SSD variants, refs LITE-544-16G…)
  - "Setup Gamer Special … 120 Hz" with "… 240 Hz" screens
  - "FULL SETUP LOKI 4/5/6" (256 vs 512 GB SSD)
  - IdeaPad 1 15IJL7 (multiple Lenovo part-number refs)

Two offers stay in one canonical only when they would pass the updated matcher:
same store + different reference ⇒ separate canonicals; otherwise identical
cpu|gpu|ram[|storage] builds may merge (cross-store duplicates keep merging).
"""
import json
import os
import sys

import psycopg

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from normalizer.normalize import (  # noqa: E402
    _refresh_canonical_stats,
    extract_specs,
    guess_category,
    normalize_brand,
    normalize_model,
)

DSN = os.getenv("DATABASE_URL", "postgresql://pricelo:pricelo@127.0.0.1:5432/pricelo")


def find_target(cur, category, config_base, store_id, ref, exclude_id):
    """Existing canonical for this exact build, passing the same-store-ref guard."""
    cur.execute(
        """SELECT id FROM canonical_products c
           WHERE c.category=%s AND c.specs->>'config_base'=%s
             AND c.id <> %s AND c.offers_count > 0
             AND NOT EXISTS (
                 SELECT 1 FROM offers ox
                 WHERE ox.canonical_id = c.id AND ox.is_active AND ox.store_id=%s
                   AND COALESCE(ox.specs_raw->>'reference','') <> %s)
           ORDER BY c.updated_at DESC LIMIT 1""",
        (category, config_base, exclude_id, store_id, ref or ""),
    )
    row = cur.fetchone()
    return row[0] if row else None


def main():
    dry = "--dry-run" in sys.argv
    conn = psycopg.connect(DSN, autocommit=True)
    split, moved = 0, 0
    with conn.cursor() as cur:
        cur.execute(
            """SELECT c.id, c.category
               FROM canonical_products c
               WHERE c.category IN ('pc-desktop','pc-laptop')"""
        )
        canonicals = cur.fetchall()
        for cid, cat in canonicals:
            cur.execute(
                """SELECT o.id, o.title_raw, o.brand, COALESCE(o.specs_raw,'{}'), o.url,
                          o.store_id, o.image_url
                   FROM offers o WHERE o.canonical_id=%s""",
                (cid,),
            )
            offs = cur.fetchall()
            if len(offs) < 2:
                continue

            # union-find over identity groups
            parent = list(range(len(offs)))
            infos = []
            for i, (oid, ot, ob, osr, ourl, sid, oimg) in enumerate(offs):
                sr = json.loads(osr) if isinstance(osr, str) else (osr or {})
                oc = guess_category(ot or "", ourl or "")
                sp = extract_specs(ot or "", oc, specs_raw=sr) if oc in ("pc-desktop", "pc-laptop") else {}
                infos.append({
                    "idx": i, "oid": oid, "title": ot or "", "brand": ob or "",
                    "url": ourl or "", "image": oimg, "store": sid,
                    "ref": sp.get("reference") or "",
                    "base": sp.get("config_base") or "",
                })

            def find(x):
                while parent[x] != x:
                    parent[x] = parent[parent[x]]
                    x = parent[x]
                return x

            def union(a, b):
                ra, rb = find(a), find(b)
                if ra != rb:
                    parent[rb] = ra

            # Two offers stay together when they are the same SKU (same ref) or
            # the same build across different stores (cross-store duplicates
            # share no reference but ARE the same product). They separate when
            # the SAME store assigned them different references — those are
            # distinct SKUs (Gamer LITE SSD variants, Setup screen variants,
            # IdeaPad part numbers).
            for i in range(len(infos)):
                for j in range(i + 1, len(infos)):
                    a, b = infos[i], infos[j]
                    if a["ref"] and b["ref"] and a["ref"] == b["ref"]:
                        union(i, j)
                        continue
                    if a["base"] and a["base"] == b["base"]:
                        if a["store"] == b["store"] and a["ref"] and b["ref"]:
                            continue
                        union(i, j)

            groups: dict[int, list] = {}
            for i in range(len(infos)):
                groups.setdefault(find(i), []).append(infos[i])
            if len(groups) <= 1:
                continue

            split += 1
            order = sorted(groups.items(), key=lambda kv: -len(kv[1]))
            primary_find, primary_grp = order[0]
            primary_rep = primary_grp[0]
            if not dry:
                sp = extract_specs(primary_rep["title"], cat, specs_raw={"reference": primary_rep["ref"]})
                cur.execute(
                    """UPDATE canonical_products
                       SET title_display=%s, brand=%s, model_norm=%s, specs=%s
                       WHERE id=%s""",
                    ((primary_rep["title"])[:300],
                     normalize_brand(primary_rep["title"], primary_rep["brand"]),
                     normalize_model(primary_rep["title"]), json.dumps(sp), cid),
                )
            for root, grp in order[1:]:
                moved += len(grp)
                if dry:
                    rep = grp[0]
                    print(f"[dry] {cat} | {rep['title'][:48]!r:50s} "
                          f"store={rep['store']} ref={rep['ref'] or '∅'} "
                          f"({len(grp)} offers) → split from {primary_rep['title'][:36]!r}")
                    continue
                rep = grp[0]
                sp = extract_specs(rep["title"], cat, specs_raw={"reference": rep["ref"]})
                target = find_target(cur, cat, sp.get("config_base") or "", rep["store"],
                                     rep["ref"], cid)
                if target is None:
                    cur.execute(
                        """INSERT INTO canonical_products
                           (category, brand, model_norm, title_display, specs, image_url)
                           VALUES (%s,%s,%s,%s,%s,%s) RETURNING id""",
                        (cat, normalize_brand(rep["title"], rep["brand"]),
                         normalize_model(rep["title"]), (rep["title"])[:300],
                         json.dumps(sp), rep["image"]),
                    )
                    target = cur.fetchone()[0]
                for o in grp:
                    cur.execute("UPDATE offers SET canonical_id=%s WHERE id=%s", (target, o["oid"]))
        if not dry:
            _refresh_canonical_stats(cur, set())
            cur.execute(
                """UPDATE canonical_products
                   SET offers_count = (SELECT COUNT(*) FROM offers
                                       WHERE canonical_id = canonical_products.id AND is_active),
                       min_price_tnd = (SELECT MIN(price_tnd) FROM offers
                                        WHERE canonical_id = canonical_products.id
                                          AND is_active AND price_tnd > 0),
                       updated_at = now()
                   WHERE category IN ('pc-desktop','pc-laptop')"""
            )
    conn.close()
    print(f"{'[dry] ' if dry else ''}split: {split} canonicals split, {moved} offers moved")


if __name__ == "__main__":
    main()