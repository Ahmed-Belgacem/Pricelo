-- Full re-normalize: rebuild all canonicals from scratch with the new
-- per-category identity-key matcher (normalizer/normalize.py).
-- Offers, price_history, events, stores are untouched (FK is ON DELETE SET NULL).
-- Steps:
--   1) run this file
--   2) python -m normalizer.normalize --limit 500
--   3) run the denorm backfill at the bottom of db/repair_split_machines.sql

BEGIN;

UPDATE offers SET canonical_id = NULL;

DELETE FROM canonical_products;

COMMIT;