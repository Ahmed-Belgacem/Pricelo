"""megapc.tn spider — incremental catalogue diff (listing-first).

The catalogue API (one POST) returns the complete product catalogue with
title/price/stock/image already inline. Per-product SSR fetches are only used
to extract exact brand + SKU for products we don't know yet. Existing products
are updated in place from the catalogue when their price/stock actually moved,
otherwise just sighted (last-seen bump). Products absent from the catalogue for
a full grace window are removed by the pipeline. A full pass is 1 API call +
~0–30 detail fetches instead of ~5,500.

Opted into diff mode via `incremental_diff = True`: the pipeline then culls by
"catalogue seen this pass" instead of tick-based staleness.
"""
import json
import re

import scrapy
from urllib.parse import urljoin

from ..items import OfferItem
from ..store_state import StoreState

API_URL = "https://apiclt.gi-ga.tech/produit/products_time_line"
API_PAYLOAD = {
    "recordByPage": 12, "pageNumber": "1",
    "categorie": {"titre": "Tout"},
    "filscateg": {"titre": "Tout"},
    "notreSelection": False, "page": 1,
    "price": {"$gte": 0, "$lte": 20000},
    "query": None, "brand": [], "valeurAttribute1": [], "sortBy": "",
}

# Gaming/tech subcategories only (see SCOPE_SUBCATS below for matching).
SCOPE_SUBCATS = {
    "CARTE GRAPHIQUE", "PROCESSEUR", "CARTE MERE", "CARTE MÈRE",
    "BARETTE MEMOIRE", "BARETTE MÉMOIRE", "DISQUE-NVME", "DISQUE-SSD",
    "DISQUE-HDD", "ALIMENTATION", "BOITIER", "REFROIDISSEMENT",
    "VENTILATEUR", "KIT UPGRADE PC",
    "PC GAMER", "FULL SETUP", "FULL SETUP PC PORTABLE", "PRO PC",
    "PC PORTABLE GAMER", "ECRANS GAMING", "ECRANS PRO",
    "CLAVIER", "SOURIS", "CASQUE", "MANETTE", "CHAISE GAMING", "TAPIS",
    "COMBO", "MICROPHONES", "WEBCAM", "TABLE DE GAMING RGB", "VOLANT",
    "CUSTOM BUILD", "POWERED BY MSI", "POWERED BY ASUS",
    "AI-READY POWERHOUSES", "CARTE RESEAU - PCI", "CARTE RÉSEAU - PCI",
}


def _norm_sub(s):
    return (s or "").upper().replace("É", "E").replace("È", "E").replace("À", "A").replace(" ", "-")


def _titre(obj):
    return obj.get("titre", "") if isinstance(obj, dict) else ""


def _ld_availability(html: str):
    for m in re.finditer(r'<script\s+type\s*=\s*"application/ld\+json">(.*?)</script>', html, re.S):
        try:
            obj = json.loads(m.group(1).strip())
        except (ValueError, json.JSONDecodeError):
            continue
        offers = obj.get("offers", {}) if isinstance(obj, dict) else {}
        if obj.get("@type") == "Product" and offers:
            return str(offers.get("availability", ""))
    return ""


def _catalog_price(p):
    """Effective (price, old_price) straight from the catalogue object."""
    base = p.get("price")
    promo = p.get("prixEnPromo")
    if promo is not None and base is not None:
        try:
            if float(promo) < float(base):
                return float(promo), float(base)
        except (TypeError, ValueError):
            pass
    return (float(base) if base is not None else None), None


def _catalog_stock(p):
    stock = p.get("stock") or 0
    if stock > 0:
        return "in"
    if bool(p.get("enArrivage")):
        return "preorder"
    return "out"


def _product_url(p):
    return f"https://megapc.tn/shop/product/{p['lien']}".split("?")[0]


class MegapcSpider(scrapy.Spider):
    name = "megapc"
    allowed_domains = ["megapc.tn", "apiclt.gi-ga.tech"]
    custom_settings = {
        "DOWNLOAD_DELAY": 1.0,
        "CONCURRENT_REQUESTS_PER_DOMAIN": 4,
        "ROBOTSTXT_OBEY": False,
        "RETRY_TIMES": 4,
        "DOWNLOAD_TIMEOUT": 45,
        "DEFAULT_REQUEST_HEADERS": {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
            "Origin": "https://megapc.tn",
            "Content-Type": "application/json",
        },
    }
    incremental_diff = True

    def start_requests(self):
        yield scrapy.Request(
            API_URL, method="POST", callback=self.parse_catalog,
            body=json.dumps(API_PAYLOAD),
            headers={"Content-Type": "application/json"},
            dont_filter=True,
        )

    async def start(self):
        for req in self.start_requests():
            yield req

    def parse_catalog(self, response):
        try:
            products = json.loads(response.text)
        except ValueError:
            self.logger.error("megapc catalog: bad JSON (%s bytes)", len(response.text))
            return
        if not isinstance(products, list):
            self.logger.error("megapc catalog: unexpected shape %r", type(products))
            return

        self.state = self.state if getattr(self, "state", None) else StoreState("megapc").load()
        scope = {_norm_sub(s) for s in SCOPE_SUBCATS}

        inscope = []
        for p in products:
            if not p.get("lien"):
                continue
            sub = _titre(p.get("filscateg"))
            if _norm_sub(sub) in scope:
                inscope.append((p, _product_url(p), sub))

        changed = 0
        sighted = 0
        missing_lien = sum(1 for p in products if not p.get("lien"))
        for p, url, sub in inscope:
            snap = self.state.snapshot(url)
            if snap is None:
                # New product: single detail fetch for brand + SKU.
                yield scrapy.Request(
                    f"https://megapc.tn/shop/product/{p['lien']}",
                    callback=self.parse_product,
                    meta={"api": p},
                )
                continue

            price, old = _catalog_price(p)
            stock = _catalog_stock(p)
            title = (snap["title_raw"] or (p.get("title") or "")).strip()
            price_changed = (snap["price_tnd"] is None) != (price is None) or (
                snap["price_tnd"] is not None and price is not None
                and abs(float(price) - float(snap["price_tnd"])) > 0.001)
            stock_changed = snap["stock_status"] != stock
            if price_changed or stock_changed:
                changed += 1
                yield OfferItem(
                    store_slug="megapc",
                    url=url,
                    title_raw=title,
                    brand=snap["brand"],
                    price_tnd=price,
                    old_price_tnd=old,
                    stock_status=stock,
                    image_url=None,
                    category_hint=sub,
                    reference=None,
                    _offer_id=snap["id"],
                )
            else:
                sighted += 1
                yield OfferItem(
                    store_slug="megapc",
                    url=url,
                    _catalog_only=True,
                    _offer_id=snap["id"],
                    title_raw=title,
                )
        self.logger.info(
            "megapc catalog: %d products (%d missing lien), %d in scope, "
            "%d sighted unchanged, %d changed, %d new fetch",
            len(products), missing_lien, len(inscope), sighted, changed,
            sum(1 for _p, _u, _s in inscope if self.state.snapshot(_u) is None),
        )

    def parse_product(self, response):
        p = response.meta["api"]
        title = (response.css("h1::text").get() or (p.get("title") or "")).strip()

        # __NEXT_DATA__ holds exact brand, SKU, promo price.
        brand = ""
        sku = ""
        promo = None
        m = re.search(
            r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',
            response.text, re.S,
        )
        if m:
            try:
                nd = json.loads(m.group(1))
                prod = nd.get("props", {}).get("pageProps", {}).get("product", {}) or {}
                marque = prod.get("marque") or {}
                brand = str(marque.get("titre", "")) if isinstance(marque, dict) else ""
                sku = str(prod.get("sku", "") or "")
                if prod.get("enPromo"):
                    promo = prod.get("prixEnPromo")
            except (ValueError, AttributeError):
                pass
        if not brand and p.get("title"):
            # Fallback: leading token of the title (e.g. "ASUS X")
            first = (p["title"].split() or [""])[0]
            brand = first[:3].upper()

        cat = _titre(p.get("categorie"))
        sub = _titre(p.get("filscateg"))

        price = p.get("price")
        if promo:
            price, old = promo, price
        else:
            old = None

        stock = p.get("stock") or 0
        arrived = bool(p.get("enArrivage"))
        if stock > 0:
            stock_status = "in"
        elif arrived:
            stock_status = "preorder"
        else:
            stock_status = "out"
        # JSON-LD on the detail page is authoritative for availability.
        avail_ld = _ld_availability(response.text)
        if "OutOfStock" in avail_ld and stock_status == "in":
            stock_status = "out" if stock <= 0 else stock_status

        imgs = p.get("gallerie") or {}
        url_photo = (imgs.get("urlPhoto") or [None])[0] if isinstance(imgs, dict) else None
        image = None
        if url_photo:
            image = "https://apibackend.megapc.tn" + url_photo if url_photo.startswith("/") else url_photo
        image = image or response.css("meta[property='og:image']::attr(content)").get()

        yield OfferItem(
            store_slug="megapc",
            url=_product_url(p),
            title_raw=title,
            brand=brand,
            price_tnd=float(price) if price is not None else None,
            old_price_tnd=float(old) if old is not None else None,
            stock_status=stock_status,
            image_url=urljoin(response.url, image) if image else None,
            category_hint=sub or cat,
            reference=sku or None,
        )