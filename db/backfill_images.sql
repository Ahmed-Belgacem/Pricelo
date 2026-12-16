-- Backfill canonical_products.image_url from the cheapest active offer's image.
-- Re-run after each re-normalize so merges surface fresh artwork.
UPDATE canonical_products cp SET
  image_url = sub.img,
  updated_at = now()
FROM (
  SELECT DISTINCT ON (o.canonical_id) o.canonical_id,
         NULLIF(btrim(o.image_url), '') AS img
  FROM offers o
  WHERE o.canonical_id IS NOT NULL AND o.is_active
    AND NULLIF(btrim(o.image_url), '') IS NOT NULL
  ORDER BY o.canonical_id, o.price_tnd ASC NULLS LAST
) sub
WHERE cp.id = sub.canonical_id
  AND (cp.image_url IS DISTINCT FROM sub.img);