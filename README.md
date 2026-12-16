# Pricelo — Tunisia price comparator (P0)

Gaming-first MVP: scrape Tunisianet + Scoop Gaming → Postgres → Next.js compare + price history.

## Quickstart

```bash
cp .env.example .env
docker compose up -d            # postgres + redis + meilisearch (P1)
python -m unittest discover -s tests -v   # no DB needed
```

## Crawl (needs Postgres up)

```bash
cd scrapers
pip install -r requirements.txt
set DATABASE_URL=postgresql://pricelo:pricelo@127.0.0.1:5432/pricelo
scrapy crawl tunisianet
scrapy crawl scoopgaming
cd ..\normalizer
python normalize.py --dry-run   # preview matching
python normalize.py             # match offers -> canonical_products
```

## Web

```bash
cd web
npm install
set DATABASE_URL=postgresql://pricelo:pricelo@127.0.0.1:5432/pricelo
npm run dev                     # http://localhost:3000
```

Pages: `/` (search + best price), `/compare/[id]` (per-store offers + history), `/api/health` (DB check).

## Notes

- Prices in TND (`NUMERIC(10,3)`). `0 DT` listings kept but flagged out/unknown.
- Events table (`added/price_drop/back_in_stock/removed/...`) feeds the P1 Discord bot.
- Never scrape on user request — scrapers write, web only reads (+Redis cache in P1).
