-- Migration: add denormalized price/count columns to canonical_products.
-- These are maintained by pipelines.py on every upsert so category/search
-- pages never need a GROUP BY + COUNT across offers.

ALTER TABLE canonical_products
  ADD COLUMN IF NOT EXISTS min_price_tnd NUMERIC(10,3),
  ADD COLUMN IF NOT EXISTS offers_count   INT NOT NULL DEFAULT 0,
  ADD COLUMN IF NOT EXISTS updated_at     TIMESTAMPTZ NOT NULL DEFAULT now();

-- Composite index for category browse pages: filter by category, sort by min_price
CREATE INDEX IF NOT EXISTS idx_canon_cat_price
  ON canonical_products (category, min_price_tnd NULLS LAST)
  WHERE offers_count > 0;

-- Backfill from current offers (run once)
UPDATE canonical_products c
SET
  min_price_tnd = sub.min_p,
  offers_count  = sub.cnt,
  updated_at    = now()
FROM (
  SELECT
    canonical_id,
    MIN(price_tnd) FILTER (WHERE is_active AND price_tnd > 0) AS min_p,
    COUNT(*) FILTER (WHERE is_active) AS cnt
  FROM offers
  WHERE canonical_id IS NOT NULL
  GROUP BY canonical_id
) sub
WHERE c.id = sub.canonical_id;
