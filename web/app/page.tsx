import { query } from "@/lib/db";
import { CATEGORIES, CATEGORY_TILES, slugToKey, type CatDef } from "@/lib/categories";

export const revalidate = 300; // ISR: list refreshes every 5 min

const PAGE = 24;

type Row = {
  id: string;
  title_display: string;
  category: string;
  brand: string;
  image_url: string | null;
  min_price: string | null;
  offers_count: number;
  stock_status: string | null;
};

async function getProducts(q: string, catKey: string, sort: string, page: number): Promise<{ rows: Row[]; total: number }> {
  const params: unknown[] = [];
  const where: string[] = [];

  if (q) {
    params.push(`%${q}%`);
    where.push(`(c.title_display ILIKE $${params.length} OR c.model_norm ILIKE $${params.length})`);
  }
  if (catKey) {
    params.push(catKey);
    where.push(`c.category = $${params.length}`);
  }
  where.push("c.offers_count > 0");
  const whereSql = where.length ? `WHERE ${where.join(" AND ")}` : "";

  // Cheapest active offer's stock status per canonical (drives the in/out badge)
  const stockSel = `(SELECT o.stock_status FROM offers o
                     WHERE o.canonical_id = c.id AND o.is_active
                     ORDER BY (o.price_tnd > 0) DESC, o.price_tnd ASC NULLS LAST, o.id
                     LIMIT 1)`;

  const totalRow = await query<{ n: number }>(
    `SELECT COUNT(*) AS n FROM canonical_products c ${whereSql}`,
    params
  );
  const total = Number(totalRow[0]?.n ?? 0);

  const order = sort === "title" || sort === "price-desc" ? "c.min_price_tnd DESC NULLS LAST" : "c.min_price_tnd ASC NULLS LAST";
  const pp = [...params, PAGE, (page - 1) * PAGE];

  const rows = await query<Row>(
    `SELECT c.id, c.title_display, c.category, c.brand, c.image_url,
            c.min_price_tnd AS min_price, c.offers_count, ${stockSel} AS stock_status
     FROM canonical_products c
     ${whereSql}
     ORDER BY ${order}
     LIMIT $${pp.length - 1} OFFSET $${pp.length}`,
    pp
  );
  return { rows, total };
}

function formatTND(v: string | null) {
  if (!v) return "—";
  return `${Number(v).toLocaleString("en-TN")} DT`;
}

type Props = {
  searchParams: { q?: string; cat?: string; sort?: string; page?: string };
};

export default async function Home({ searchParams }: Props) {
  const q = (searchParams.q ?? "").trim();
  const sort = searchParams.sort ?? "price";
  const pageSel = Math.max(1, parseInt(searchParams.page ?? "1", 10) || 1);

  // Search-first: no query and no category → static shell, no DB hit
  const catKey = searchParams.cat ? (slugToKey(searchParams.cat) ?? "") : "";
  const activeCat: CatDef | undefined = CATEGORIES.find((c) => c.key === catKey);
  const hasQuery = Boolean(q || catKey);

  let rows: Row[] = [];
  let total = 0;
  let dbError: string | null = null;
  try {
    if (hasQuery) {
      const res = await getProducts(q, catKey, sort, pageSel);
      rows = res.rows;
      total = res.total;
    }
  } catch (e) {
    dbError = e instanceof Error ? e.message : String(e);
  }

  const grid = rows.slice(0, PAGE);
  const from = total > 0 ? (pageSel - 1) * PAGE + 1 : 0;
  const to = Math.min(from + grid.length - 1, total);

  return (
    <div>
      <section className="hero">
        <h1>
          The lowest price, <em>without</em> 20+ tabs open.
        </h1>
        <p className="hero-sub">
          Compare live prices in dinars across Tunisian stores — one tab for every price tag, stock status and price history.
        </p>
        <form method="get" action="/" className="search-wrap" role="search">
          <div className="search-row">
            <input
              name="q"
              defaultValue={q}
              placeholder="Search: RTX 5070, Ryzen 5, 27in 144Hz monitor…"
              aria-label="Search for a product"
              autoComplete="off"
              autoFocus
            />
            <button className="search-btn" type="submit">
              Search
            </button>
          </div>
        </form>
      </section>

      <div className="cat-grid" aria-label="Browse by category">
        {CATEGORY_TILES.map((c) => (
          <a key={c.key} className="cat-tile" href={`/?cat=${c.slug}`}>
            {c.label}
          </a>
        ))}
      </div>

      <div className="section-head">
        <h2>
          {q ? `Results for “${q}”` : activeCat ? activeCat.label : "Browse products"}
        </h2>
        <p>
          {activeCat ? activeCat.key : "all"} · {from}–{to} of {total} shown
        </p>
      </div>

      <div className="sort-row" style={{ marginBottom: 14 }}>
        <a className={`sort-btn ${sort === "price" ? "active" : ""}`}
           href={buildPageHref(q, activeCat, "price", 1)}>
          Price: low→high
        </a>
        <a className={`sort-btn ${sort === "price-desc" ? "active" : ""}`}
           href={buildPageHref(q, activeCat, "price-desc", 1)}>
          Price: high→low
        </a>
      </div>

      {!hasQuery && (
        <div className="alert-empty" role="status">
          <p style={{ margin: 0 }}>
            Pick a category or search above to see live prices. Data updates every 2 hours.
          </p>
        </div>
      )}

      {dbError && (
        <p className="alert alert-error" role="alert">
          Database not connected ({dbError}). Run <code>docker compose up -d</code> then seed data.
        </p>
      )}

      {hasQuery && !dbError && grid.length === 0 && (
        <div className="alert-empty" role="status">
          <p style={{ margin: 0 }}>
            No products yet{q ? ` for “${q}”` : ""}. Run a crawl: <code>cd scrapers &amp;&amp; scrapy crawl tunisianet</code>
          </p>
        </div>
      )}

      <div className="product-grid">
        {grid.map((r) => (
          <a key={r.id} href={`/compare/${r.id}`} className="card">
            <div className="card-thumb">
              {r.image_url ? (
                <img
                  src={r.image_url}
                  alt={r.title_display}
                  loading="lazy"
                  width={600}
                  height={600}
                />
              ) : (
                <div className="card-thumb-fallback" aria-hidden="true">
                  {r.brand ? r.brand[0] : r.category[0]?.toUpperCase()}
                </div>
              )}
            </div>
            <div className="card-title">{r.title_display}</div>
            <div className="card-price">
              {formatTND(r.min_price)} <small>TND</small>
            </div>
            <div className="card-meta">
              <span className={`stock-badge stock-${r.stock_status ?? "unknown"}`}>
                {r.stock_status === "in" ? "In stock" : r.stock_status === "out" ? "Out of stock" : r.stock_status === "preorder" ? "Preorder" : "Unknown"}
              </span>
              <span>{r.offers_count} offer(s)</span>
            </div>
          </a>
        ))}
      </div>

      {hasQuery && grid.length >= PAGE && (
        <div className="page-row">
          {pageSel > 1 && (
            <a className="sort-btn" href={buildPageHref(q, activeCat, sort, pageSel - 1)}>← Prev</a>
          )}
          <a className="sort-btn" href={buildPageHref(q, activeCat, sort, pageSel + 1)}>Next →</a>
        </div>
      )}
    </div>
  );
}

function buildPageHref(q: string, cat: CatDef | undefined, sort: string, page: number) {
  const sp = new URLSearchParams();
  if (q) sp.set("q", q);
  if (cat) sp.set("cat", cat.slug);
  sp.set("sort", sort);
  sp.set("page", String(page));
  return `/?${sp.toString()}`;
}
