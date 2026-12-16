import { query } from "@/lib/db";

export const revalidate = 600;

type Offer = {
  id: string;
  store: string;
  url: string;
  title_raw: string;
  price_tnd: string | null;
  old_price_tnd: string | null;
  stock_status: string;
  image_url: string | null;
};

type Canon = { title_display: string; image_url: string | null; brand: string };

type Hist = { price_tnd: string | null; stock_status: string; scraped_at: string };

type Bench = { game: string; resolution: string; avg_fps: string };

function formatTND(v: string | null) {
  if (!v) return "—";
  return `${Number(v).toLocaleString("en-TN")} DT`;
}

async function FpsPerDinar({ productId, bestPrice }: { productId: string; bestPrice: string | null }) {
  const price = Number(bestPrice ?? 0);
  let benches: Bench[] = [];
  try {
    benches = await query<Bench>(
      `SELECT b.game, b.resolution, b.avg_fps
       FROM benchmarks b
       JOIN canonical_products c ON c.id = b.canonical_id
       WHERE c.id = $1
       ORDER BY b.resolution, b.avg_fps DESC`,
      [productId]
    );
  } catch {
    benches = [];
  }

  if (benches.length === 0 || !price) return null; // no data yet → hide gracefully

  return (
    <div>
      <div className="section-head">
        <h2>FPS / Dinars</h2>
        <p>benchmark performance against current best price</p>
      </div>
      <div className="offer-list">
        {benches.map((b, i) => {
          const fps = Number(b.avg_fps);
          const fpsPer = (fps / price).toFixed(2);
          return (
            <div key={i} className="offer-row" style={{ gridTemplateColumns: "1fr 1fr 1fr", borderTop: "1px solid var(--line)" }}>
              <div className="offer-store">{b.game}</div>
              <div className="offer-price">{b.avg_fps} fps @ {b.resolution}</div>
              <div className="offer-stock">{fpsPer} fps/TND</div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export default async function ComparePage({ params }: { params: { id: string } }) {
  let title = "Product";
  let canonImg: string | null = null;
  let brand = "";
  let offers: Offer[] = [];
  let hist: Hist[] = [];
  let err: string | null = null;
  try {
    const canon = await query<Canon>(
      "SELECT title_display, image_url, brand FROM canonical_products WHERE id=$1", [params.id]);
    title = canon[0]?.title_display ?? "Product";
    canonImg = canon[0]?.image_url ?? null;
    brand = canon[0]?.brand ?? "";
    offers = await query<Offer>(
      `SELECT o.id, s.name AS store, o.url, o.title_raw, o.price_tnd, o.old_price_tnd,
              o.stock_status, o.image_url
       FROM offers o JOIN stores s ON s.id = o.store_id
       WHERE o.canonical_id=$1 AND o.is_active ORDER BY o.price_tnd NULLS LAST`,
      [params.id]);
    hist = await query<Hist>(
      `SELECT h.price_tnd, h.stock_status, h.scraped_at FROM price_history h
       JOIN offers o ON o.id=h.offer_id WHERE o.canonical_id=$1
       ORDER BY h.scraped_at DESC LIMIT 60`,
      [params.id]);
  } catch (e) {
    err = e instanceof Error ? e.message : String(e);
  }

  if (err) return <p className="alert alert-error" role="alert">DB error: {err}</p>;

  const best = offers.find((o) => o.price_tnd && Number(o.price_tnd) > 0);
  const maxHist = Math.max(1, ...hist.map((h) => Number(h.price_tnd ?? 0)));

  return (
    <div>
      <a href="/" className="back-link">← Back to results</a>
      <div className="compare-head">
        {canonImg && (
          <div className="compare-thumb">
            <img
              src={canonImg}
              alt={title}
              width={600}
              height={600}
            />
          </div>
        )}
        <div>
          {brand && <div className="card-cat">{brand}</div>}
          <h1 className="compare-title reveal">{title}</h1>
        </div>
      </div>

      {best ? (
        <div className="bezel reveal reveal-d1">
          <div className="bezel-inner best-tile">
            <div>
              <div className="card-cat">Best price · {best.store}</div>
              <div className="best-price">{formatTND(best.price_tnd)}</div>
              <div className="best-store">{best.stock_status} · {offers.length} offer(s) tracked</div>
            </div>
            <a href={best.url} target="_blank" rel="noreferrer" className="btn-primary">
              See the deal
              <span className="nav-cta-icon" aria-hidden="true">↗</span>
            </a>
          </div>
        </div>
      ) : (
        <div className="alert-empty" role="status">
          <p style={{ margin: 0, fontWeight: 700, color: "var(--ink)" }}>No live offers with a price</p>
          <p style={{ margin: "8px 0 0" }}>Stores have not returned a price above 0 for this product yet.</p>
        </div>
      )}

      <div className="section-head">
        <h2>Offers ({offers.length})</h2>
        <p>sorted low to high · TND</p>
      </div>

      <FpsPerDinar productId={params.id} bestPrice={best?.price_tnd ?? null} />

      {offers.length === 0 ? (
        <div className="alert-empty" role="status">Waiting for the next store crawl.</div>
      ) : (
        <div className="offer-list">
          {offers.map((o) => {
            const isBest = best?.id === o.id;
            return (
              <div key={o.id} className={`offer-row${isBest ? " is-best" : ""}${o.image_url ? " has-thumb" : ""}`}>
                {o.image_url && (
                  <div className="offer-thumb">
                    <img
                      src={o.image_url}
                      alt={o.title_raw}
                      loading="lazy"
                      width={80}
                      height={80}
                    />
                  </div>
                )}
                <div className="offer-store">
                  {o.store}
                  {isBest && <span className="offer-badge">Best</span>}
                </div>
                <div className="offer-price">{formatTND(o.price_tnd)}</div>
                <div className="offer-stock">{o.stock_status}</div>
                <div>
                  <a href={o.url} target="_blank" rel="noreferrer" className="offer-link">
                    See →
                  </a>
                </div>
              </div>
            );
          })}
        </div>
      )}

      <div className="section-head">
        <h2>History ({hist.length})</h2>
        <p>last 60 readings</p>
      </div>
      {hist.length === 0 ? (
        <div className="alert-empty" role="status">No history yet. Check back after two crawls.</div>
      ) : (
        <ul className="hist">
          {hist.slice(0, 20).map((h, i) => {
            const pct = Math.max(4, Math.round((Number(h.price_tnd ?? 0) / maxHist) * 100));
            return (
              <li key={i}>
                <span>{new Date(h.scraped_at).toLocaleString("en-TN")}</span>
                <span className="hist-bar" aria-hidden="true"><i style={{ width: `${pct}%` }} /></span>
                <span>{h.price_tnd ?? "—"} DT</span>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
