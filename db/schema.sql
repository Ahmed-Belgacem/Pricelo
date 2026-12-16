-- Pricelo P0 schema: source of truth in Postgres.
-- Conventions: prices in millimes? No — store TND as NUMERIC(10,3) (Tunisian prices use 3 decimals).

CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ── Stores ──────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS stores (
  id SMALLSERIAL PRIMARY KEY,
  slug TEXT UNIQUE NOT NULL,          -- tunisianet, scoopgaming, ...
  name TEXT NOT NULL,
  base_url TEXT NOT NULL,
  parser_version TEXT NOT NULL DEFAULT 'v1',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

INSERT INTO stores (slug, name, base_url) VALUES
  ('tunisianet',  'Tunisianet',  'https://www.tunisianet.com.tn'),
  ('scoopgaming', 'Scoop Gaming','https://www.scoopgaming.com.tn')
ON CONFLICT (slug) DO NOTHING;

-- ── Canonical products (one row per real-world product) ─
CREATE TABLE IF NOT EXISTS canonical_products (
  id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  category TEXT NOT NULL,             -- gpu, cpu, pc-laptop, monitor, ...
  brand TEXT NOT NULL DEFAULT '',
  model_norm TEXT NOT NULL DEFAULT '', -- normalized model key for matching
  title_display TEXT NOT NULL,        -- best human title seen so far
  specs JSONB NOT NULL DEFAULT '{}',  -- {chipset, vram_gb, ...}
  image_url TEXT,
  min_price_tnd NUMERIC(10,3),        -- denormalized: MIN(active price)
  offers_count INT NOT NULL DEFAULT 0,-- denormalized: COUNT(active offers)
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_canon_category ON canonical_products (category);
CREATE INDEX IF NOT EXISTS idx_canon_model_trgm ON canonical_products USING gin (model_norm gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_canon_cat_price ON canonical_products (category, min_price_tnd NULLS LAST) WHERE offers_count > 0;

-- ── Offers (one row per store listing) ──────────────────
CREATE TABLE IF NOT EXISTS offers (
  id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  canonical_id UUID REFERENCES canonical_products(id) ON DELETE SET NULL,
  store_id SMALLINT NOT NULL REFERENCES stores(id),
  url TEXT UNIQUE NOT NULL,
  title_raw TEXT NOT NULL,
  brand TEXT NOT NULL DEFAULT '',
  price_tnd NUMERIC(10,3),
  old_price_tnd NUMERIC(10,3),
  currency TEXT NOT NULL DEFAULT 'TND',
  stock_status TEXT NOT NULL DEFAULT 'unknown', -- in | out | preorder | unknown
  image_url TEXT,
  specs_raw JSONB NOT NULL DEFAULT '{}',
  first_seen_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  last_seen_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  is_active BOOLEAN NOT NULL DEFAULT TRUE
);
CREATE INDEX IF NOT EXISTS idx_offers_store ON offers (store_id);
CREATE INDEX IF NOT EXISTS idx_offers_canon ON offers (canonical_id);
CREATE INDEX IF NOT EXISTS idx_offers_price ON offers (price_tnd) WHERE is_active;
CREATE INDEX IF NOT EXISTS idx_offers_title_trgm ON offers USING gin (title_raw gin_trgm_ops);

-- ── Price history (append-only, only on change) ─────────
CREATE TABLE IF NOT EXISTS price_history (
  id BIGINT GENERATED ALWAYS AS IDENTITY,
  offer_id UUID NOT NULL REFERENCES offers(id) ON DELETE CASCADE,
  price_tnd NUMERIC(10,3),
  old_price_tnd NUMERIC(10,3),
  stock_status TEXT NOT NULL,
  scraped_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (offer_id, scraped_at)
);
CREATE INDEX IF NOT EXISTS idx_ph_offer_time ON price_history (offer_id, scraped_at DESC);

-- ── Events (feeds Discord bot + alerts) ─────────────────
CREATE TABLE IF NOT EXISTS events (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  offer_id UUID NOT NULL REFERENCES offers(id) ON DELETE CASCADE,
  type TEXT NOT NULL,                 -- added | removed | price_drop | price_up | edited | back_in_stock | out_of_stock
  diff JSONB NOT NULL DEFAULT '{}',   -- {old_price, new_price, ...}
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  dispatched_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_events_type_time ON events (type, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_events_undispatched ON events (created_at) WHERE dispatched_at IS NULL;

-- ── Benchmarks (P0 table, seeded in P2) ─────────────────
CREATE TABLE IF NOT EXISTS benchmarks (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  canonical_id UUID REFERENCES canonical_products(id) ON DELETE CASCADE,
  component_key TEXT NOT NULL,        -- e.g. "rtx-5070-ti" (stable key even before matching)
  game TEXT NOT NULL,
  resolution TEXT NOT NULL,           -- 1080p | 1440p | 4K
  avg_fps NUMERIC(7,2) NOT NULL,
  source TEXT NOT NULL DEFAULT '',
  source_url TEXT NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (component_key, game, resolution)
);
