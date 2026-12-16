import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Loading — Pricelo",
};

export default function Loading() {
  return (
    <div>
      <section className="hero">
        <h1>The lowest price, <em>without checking</em> six stores.</h1>
        <p className="hero-sub">Loading live prices…</p>
      </section>
      <div className="product-grid" aria-busy="true">
        {Array.from({ length: 6 }).map((_, i) => (
          <div key={i} className="card" style={{ minHeight: 140, opacity: 0.5, color: "var(--muted)" }}>
            <div className="card-thumb" style={{ minHeight: 80 }} />
            <div className="card-title">Loading product…</div>
            <div className="card-price">— DT</div>
            <div className="card-meta">
              <span className="stock-badge stock-unknown">Loading</span>
              <span>0 offer(s)</span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
