-- Repair: re-split machine canonicals that were over-merged by the fuzzy matcher.
-- Fix: different cpu+gpu+ram configs must never share a canonical product row.
-- Run AFTER updating normalizer (config-key gating). Steps:
--   1) unlink machine offers
--   2) drop empty machine canonicals
--   3) python -m normalizer.normalize   (recreates per-config canonicals)
--   4) re-run this denorm backfill at the end.

BEGIN;

-- 1) Unlink all offers belonging to machine canonicals
UPDATE offers o
SET canonical_id = NULL
WHERE o.canonical_id IN (
  SELECT id FROM canonical_products
  WHERE category IN ('pc-desktop', 'pc-laptop')
);

-- 2) Drop the now-empty machine canonicals (they get recreated by config)
DELETE FROM canonical_products
WHERE category IN ('pc-desktop', 'pc-laptop')
  AND id NOT IN (SELECT DISTINCT canonical_id FROM offers WHERE canonical_id IS NOT NULL);

COMMIT;

-- 3) Denorm backfill (run after normalizer re-run):
UPDATE canonical_products c
SET
  min_price_tnd = sub.min_p,
  offers_count  = sub.cnt,
  updated_at    = now()
FROM (
  SELECT canonical_id,
         MIN(price_tnd) FILTER (WHERE is_active AND price_tnd > 0) AS min_p,
         COUNT(*) FILTER (WHERE is_active) AS cnt
  FROM offers WHERE canonical_id IS NOT NULL
  GROUP BY canonical_id
) sub
WHERE c.id = sub.canonical_id;

-- 4) Remove stale canonicals left with no live offers after the split
DELETE FROM canonical_products c
WHERE c.offers_count = 0
  AND NOT EXISTS (SELECT 1 FROM offers o WHERE o.canonical_id = c.id AND o.is_active);