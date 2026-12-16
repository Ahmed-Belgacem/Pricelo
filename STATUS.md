# STATUS.md

## Overview
Pricelo — Tunisian gaming price comparison. Next.js frontend + Postgres + Scrapy + normalizer.
Active: 8,756 offers · 7,163 canonicals · 251 cross-store canonicals · 42 un-linked empty-title offers.

## Active Issues
- Machine SKU separation now reference-based: same store + different store-local reference ⇒ separate canonical (fixes the over-merged "Gamer LITE", "Setup Gamer Special", "IdeaPad part-number" canonicals). 289 canonicals split, 559 offers moved. 47 unit tests passing (38 classifier + 9 utils) → +5 diff-helper tests = 52.
- **Incremental crawler (megapc + scheduler) shipped; live in DB**: megapc now a catalogue-diff spider (1 POST + 0–30 detail fetches per cycle vs ~5,500). Scheduler runs per-store on independent intervals with persistent state. 2 catalog-ghost products (404 detail pages) stay sighted; ~21 ghosts re-probed each cycle (cheap) — cache skip-list later.
- Cross-store machine canonicals currently 0 — Tunisian stores carry unique assortments, so cross-store duplicates are inherently rare; 251 cross-store canonicals overall.
- `custom_build` tile holds only 1 genuine product ("MEGA PC RTX 4060 TI 16GB") — real "Full Setup"/"Workstation" builds live in `pc-desktop`. Decision needed on what the Builds tile should show.
- 42 Mytek offers have EMPTY titles (upstream listing bug, Cloudflare-blocked URLs) and are un-linked (unmatchable) — they never appear on the site.

## Done
- ✅ **Incremental crawler — megapc catalogue diff**: full pass is now 1 catalogue API POST + detail fetches only for brand-new products. Existing products sighted (5,454 last cycle) or updated in place from catalogue price/stock (35 last cycle). Removal is authoritative: active offers absent from the catalogue for `CRAWL_GRACE_HOURS` (default 3) are removed with proper events + canonical stats. Refs/brand preserved on changed items (snapshot carries them). Fixes a mid-run `KeyError 'lien'` (3 products lacked lien; now skipped).
- ✅ **Scheduler per-store**: `scheduler/run.py` rewritten for independent per-store intervals (megapc 60 min, others default 120), persistent `.crawl_state.json` per store, `--store <slug>` force, `--loop` checks every 60 s (no more up-to-150-min stagger inside a 120-min window). Matcher runs once after due stores.
- ✅ **megapc empty-brand data repair**: a brand-clear bug in the first diff run touched 564 offers; fixed the spider (snapshot carries brand) and restored all 564 via `scrapers/repair_megapc_brand.py` (562 auto + 2 manual ghost IDs).
- ✅ **Machine SKU over-merge fixed**: `config_base` was `cpu|gpu|ram` only + `similarity > 0.7`, so different SKUs with near-identical titles merged (Gamer LITE SSD variants LITE-544-16G vs …-512G; Setup Gamer 120 Hz vs 240 Hz screens; IdeaPad 1 15IJL7 part numbers 82LX00…; LOKI 4/5/6 256 vs 512 GB). Fixes:
  - `extract_storage_gb()` — storage only trusted when adjacent to a drive word (ssd/hdd/nvme/emmc) → appended to `config_base` (256 ≠ 512)
  - Store-local `reference` is the authority within a store: `match_unmatched()` exact-model-norm hit and config fallback both refuse a canonical that already holds a same-store offer with a different reference; cross-store duplicates still merge on identical build
  - `scripts/split_machine_variants.py` de-merges existing canonicals (union-find: same ref / cross-store same build ⇒ keep, same-store diff ref ⇒ split; 289 canonicals, 559 offers)
- ✅ **Color variants split permanently**: `scripts/split_color_variants.py` moved 93 color groups (chair/case/mousepad) out of mixed canonicals; Dowinx LS6670 Gris now separate from White/Blue/Rouge/Vert/Purple per user decision (colors are real SKU attributes; noir/black and blanc/white still align cross-store).
- ✅ **Reclassification executed**: 72 canonicals (MSI Thin/Cyborg/Katana laptops from `ssd`/`other` → `pc-laptop`; Gigabyte H510M/H610M/X870E boards from `ram`/`other` → `motherboard`; DJI Mic Mini + Razer Seiren BT → micro), 188 offers re-matched.
- ✅ **Classification regressions fixed**: `(?:gf|gp|ge|gl|gv)\d{2}` removed from LAPTOP_SERIES_RE (GV60 streaming mic was read as a laptop); `\bmic\b` added to the mic rule (excludes `pack/bundle/promo/combo`); MSI Raider GE… added; numeric MSI series accept trailing letters (`Thin 11UC`).
- ✅ **42-offer Mytek monitor canonical fixed**: `match_unmatched()` skips blank titles, `mytek.py` skips title-less blocks; 42 empty-title offers un-linked + 1 junk canonical deleted.
- ✅ **Monitor match-key fallback**: `redragon|||` collision fixed — monitors with no size/refresh/code now fall back to brand+slug (Redragon Thugga II ≠ Neapolis II).
- ✅ **~80 brands added** to BRANDS/BRAND_ALIAS from live data (segoter/segotep, inter-tech, arktek, asrock, evga, noctua, seasonic, steelseries, sk hynix, etc.); fixed duplicate dict key + `alieware` typo.
- ✅ Reclassification executed (2nd pass): 330 canonicals reclassified, 340 offers unlinked + re-matched. cpu: 78 → 245; custom_build: 157 → 1; other: 1,192 → 1,088.
- ✅ **Legion/peripheral classification fix**: `LAPTOP_SERIES_RE` matched ANY "Legion <code>". Fixed by:
  - Lenovo peripherals pinned BEFORE the laptop rule via model prefix (M=mouse, K|KM=keyboard, H=headset, R=monitor, "Gaming Control"=mousepad); real Legion machines (5/7/9/Pro/Y-series, e.g. Y9000P) stay laptops
  - Laptop rule re-scoped: bare `g14-g17` removed (caught "ARKTEK G17 CASE" → now case); ROG-prefixed G-series kept
  - Ram sticks fixed: "Barrette Mémoire … POUR PC PORTABLE" pinned before "pc portable" → `ram`
  - Bare CPUs rescued: "Processeur AMD Ryzen 9 7950X BOX" / bare Ryzen/Core-i-X / Athlon / Xeon / EPYC → `cpu`; guarded so "PC PROBOX … Core i5 … - 16Go" stays `pc-desktop`
  - `custom_build` override now only fires when guess_category says pc-desktop/pc-laptop
- ✅ **Cooler misclassification fixed**: SEGOTEP LUMOS GS4, Mars Gaming MC-KX/MC-NEO/MC61, INTER-TECH ARGUS SU-280, MARS MCPU-XT/XU9, Aerocool Rime 4, DeepCool AK620 etc. landed in `pc-desktop`. pc-desktop `tower\b` rule now excludes cooler markers (cpu cooler / cooling fan / dual tower / lumos / rime N / mc-kx / mc-neo / mcpu-); 12/12 rechecked + `--reclassify` executed (13 canonicals → cooler).
- ✅ **Cross-store matching overhaul**: 10 changes across normalizer/normalize.py (see prior entries below).
- ✅ **Spacenet.tn spider**: PrestaShop 1.7, listing selector fixed (`div.product-miniature`). 123 offers scraped.
- ✅ **Motherboard Intel chipsets**: `\b(?:gigabyte|msi|asus|asrock|biostar)\s+(?:h|b|z|x)\d{3}[a-z]{0,2}\b` → GIGABYTE H610M S2H/Micro-ATX boards now `motherboard`, not `ram` (prev weak DDR4 rule).

## Done (prior)
- ✅ **Category backfill executed**: `--backfill-categories` reclassified 89/2143 canonicals against live DB.
- ✅ User-reported rows fixed: `CRUCIAL BX500 SSD 2.5"` (240Gb + 1TB) now `ssd`; `Clavier Gamer Trust GTX 835` now `keyboard`.
- ✅ `guess_category()` rewritten with 3-tier precedence: STRONG title words (authoritative) → URL hint (ambiguous only) → WEAK hints. URL can no longer override a strong title signal.
- ✅ Accessory words (`casque/clavier/souris/micro/webcam`) beat chipset tokens — "GTX 835" keyboard, "RTX"-named headset no longer classified as GPU.
- ✅ Storage drives checked before machine/monitor rules (`2.5"` SSD no longer reads as screen size); SSD/HDD items with `case|boîtier|dock` are enclosures → `case`, not `ssd`; `strix scope` → `keyboard`.
- ✅ Case fans (`VENTILATEUR BOITIER`, `masterfan`) → `cooler`; bare `châssis` alone no longer → `case`.
- ✅ Leading `Écran|Ecran|Monitor` anchor → `monitor` even when title says "PC Gamer" / has a webcam.
- ✅ "Pc Gamer …" laptops (Asus TUF F16/FA506/A14, MSI Thin/Katana 17, Lenovo LOQ, Gigabyte G6) → correct `pc-laptop` / `pc-desktop` distinction.
- ✅ Old `desktop`/`ecrans-gaming` URL fallbacks cleaned up (Logitech MK120 combo no longer → `pc-desktop`; `ecrans-gaming` → `monitor` not `pc-desktop`).
- ✅ Category classification indentation bug fixed (peripheral/component checks were nested inside the "pc gamer" branch).
- ✅ `url_hint` wired into `guess_category()`: leaf URL segment + whole-path fallbacks used as hints; `match_unmatched()` now passes offer URL.
- ✅ Webcam + broadened chair detection.
- ✅ Sort labels now match actual ordering (price-desc; old `title` handled as alias).
- ✅ Web frontend (Next.js 14), DB models + API, product detail pages, theme toggle, responsive design.
- ✅ Database connectivity, home page with search/categories/pagination.
- ✅ **Motherboard + Mousepad categories added** to `web/lib/categories.ts` and `guess_category()`.
- ✅ **ASUS ROG peripherals** → correct categories: mouse lines (Keris, Gladius, Strix Impact, Chakram, P507), headset lines (Delta, Strix Go, Theta), case (Strix Helios), motherboard lines (Maximus, Crosshair, TUF Gaming B/X/A chipsets), mousepad lines (Sheath, Scabbard, Strix Slice).
- ✅ **Nitro V laptop series** regex fixed to handle `Nitro V 15` (space between V and number).
- ✅ **Motherboard regex** `carte\s+m[éeè]re` fixed to match French è (grave accent); TUF Gaming / Strix B/Z chipset pattern extended for 4-char chipsets (A620M, B650M, etc.).
- ✅ **Spacenet.tn spider** created (PrestaShop 1.7, `medicine_theme_5`, 26 categories covering PC, gaming, composants, peripheriques).
- ✅ **Scheduler** updated: `CRAWL_STORES` default now includes `spacenet`; `run_match()` wired after every crawl pass.
- ✅ **30 unit tests passing** (24 category regressions + 6 normalize/config tests).

## What To Do Next (next session — full task list, in this order)

1. **Validate megapc diff crawler across cycles**: run 2–3 more `python -m scheduler.run --store megapc` passes; confirm 0 wrongful culls, events fire on price/stock change, last_seen bumps on sighted, `.crawl_state.json` updates. Watch for any differentiated edge cases before Phase B.
2. **Phase B — PrestaShop listing-diff** (tunisianet, spacenet, sbsinformatique)
   - Confirm each store's listing card exposes a price (`article.product-miniature span.price`, `.product-price` …) — if yes: listing-only for price/stock, detail fetch ONLY for new offers; if not: extend diff to detail-only-for-changed.
   - Port the megapc pattern: `StoreState` snapshot + `_catalog_only` sighting + `incremental_diff = True`, listing pages feed a full URL set; run pipeline `_cull_and_touch` (grace `CRAWL_GRACE_HOURS`).
   - Verify per store: new offers get reference ✓, changed emit events ✓, missing get removed after grace ✓.
3. **megapc ghost skip-list**: stop re-probing the ~21 catalog products whose detail pages 404 — persist probed-404 liens (state file or a `skipped_products` table) and skip on future cycles.
4. **Full recrawl of remaining stores**: `python -m scheduler.run --store tunisianet`, then `--store spacenet` (only 123/935 done), `--store sbsinformatique`, `--store scoopgaming`, `--store mytek` (403/Cloudflare caveat). Run one at a time, poll the log tail; DON'T wait for `&` jobs in the bash tool.
5. **First live `--loop` soak**: let `python -m scheduler.run --loop` run a while and confirm per-store intervals (megapc 60 / others 120) fire independently and the matcher runs after due stores.
6. **Verify post-split UI**: motherboard / chair / cooler / "Builds" tiles on the frontend after today's 289 machine + 93 color splits; also confirm cross-store groups (e.g. LOKI) still render merged.
7. **ESLint**: configure so `next lint` runs non-interactively.

Verification numbers to re-confirm when starting: megapc active = 5,489, empty-brand = 0, unmatched = 0; 52 Python tests green; IdeaPad 8 canonicals, Gamer LITE 5500GT 12.

Gotchas recorded: run the matcher + `--reclassify` + split scripts in order after any classifier/match-key change; never let a partially-failed diff crawl cull offers (grace guard exists; check `.crawl.lock` before running); background jobs must be polled via their log files, not waited on.

## Known Issues
- ESLint not configured yet
- Cross-store matching inherently limited by unique product assortments across Tunisian stores (251/7,163 currently)
- Spacenet spider only partially crawled (123/935 products — needs full run with longer timeout)
- mytek.tn listing pages 403 to `urllib` (Cloudflare); scraper paths work via Scrapy
- Empty-title Mytek offers (42) stay un-matched by design

## Dependencies
- PostgreSQL, Next.js (React 18), TypeScript, Tailwind, Scrapy, psycopg

## Commands
```bash
cd web && npm run dev        # dev server
npm run lint                 # ESLint (needs setup)
cd web && npx tsc --noEmit   # typecheck
cd web && npm run build      # production build
python -m unittest discover -s tests -v   # Python tests (cd repo root)
python -m normalizer.normalize            # match offers (cd repo root)
python -m normalizer.normalize --dry-run  # preview
python -m normalizer.normalize --backfill-categories  # reclassify 'other' canonicals
python -m normalizer.normalize --reclassify           # reclassify ALL + rematch
python scripts/split_machine_variants.py --dry-run    # de-merge same-store SKUs (different refs)
python scripts/split_color_variants.py --dry-run      # de-merge color-variant canonicals
python -m scheduler.run                  # run every store that is due now
python -m scheduler.run --loop           # continuous per-store scheduler
python -m scheduler.run --store megapc   # force a single store
```