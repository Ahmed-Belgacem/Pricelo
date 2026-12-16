"""SpaceNet.tn spider (PrestaShop 1.7, medicine_theme_5).

Tech/gaming retailer with multiple physical stores across Tunisia.
Same PrestaShop 1.7 + amazzingfilter stack as sbsinformatique;
identical product-page structure (JSON-LD, h1[itemprop=name], etc.).
"""
import json
import re

import scrapy
from urllib.parse import urljoin

from ..items import OfferItem
from ..utils import parse_price_tnd

CATEGORIES = [
    # PC Portable
    "https://spacenet.tn/74-pc-portable-tunisie",
    "https://spacenet.tn/204-pc-portable-gamer-tunisie",
    # PC Desktop / Gamer
    "https://spacenet.tn/203-pc-gamer-tunisie",
    "https://spacenet.tn/205-ordinateur-de-bureau-gamer-tunisie",
    "https://spacenet.tn/80-pc-tout-en-un-tunisie",
    # Ecrans
    "https://spacenet.tn/82-ecran-ordinateur-tunisie",
    "https://spacenet.tn/388-ecran-gamer-tunisie",
    # Composants
    "https://spacenet.tn/21-carte-graphique",
    "https://spacenet.tn/20-processeur",
    "https://spacenet.tn/22-carte-mere",
    "https://spacenet.tn/25-barrette-memoire",
    "https://spacenet.tn/236-disque-dur-ssd-tunisie",
    "https://spacenet.tn/41-alimentation",
    "https://spacenet.tn/27-boitier",
    "https://spacenet.tn/336-refroidisseurs",
    # Peripheriques
    "https://spacenet.tn/675-clavier",
    "https://spacenet.tn/221-clavier-gamer",
    "https://spacenet.tn/676-souris",
    "https://spacenet.tn/219-souris-gamer",
    "https://spacenet.tn/636-tapis-souris",
    "https://spacenet.tn/220-tapis-de-souris-gamer",
    "https://spacenet.tn/561-casque",
    "https://spacenet.tn/259-micro-casque-gamer",
    "https://spacenet.tn/613-microphone-gaming",
    # Gaming lifestyle
    "https://spacenet.tn/282-chaise-gaming",
]


def _ld_product(html: str):
    """Extract the schema.org Product block from a page's JSON-LD."""
    for m in re.finditer(r'<script\s+type\s*=\s*"application/ld\+json">(.*?)</script>', html, re.S):
        try:
            obj = json.loads(m.group(1).strip())
        except (ValueError, json.JSONDecodeError):
            continue
        if isinstance(obj, dict) and obj.get("@type") == "Product":
            return obj
    return None


class SpacenetSpider(scrapy.Spider):
    name = "spacenet"
    allowed_domains = ["spacenet.tn", "www.spacenet.tn"]
    custom_settings = {
        "DOWNLOAD_DELAY": 1.2,
        "CONCURRENT_REQUESTS_PER_DOMAIN": 4,
        "ROBOTSTXT_OBEY": False,
        "RETRY_TIMES": 4,
        "DOWNLOAD_TIMEOUT": 45,
    }

    def start_requests(self):
        for url in CATEGORIES:
            yield scrapy.Request(url, callback=self.parse_listing,
                                 meta={"category": url, "page": 1})

    async def start(self):
        for req in self.start_requests():
            yield req

    def parse_listing(self, response):
        category = response.meta["category"]
        links = response.css(
            ".product-miniature a.product-thumbnail::attr(href), "
            ".product-miniature a.thumbnail.product-thumbnail::attr(href), "
            ".product-miniature h3 a::attr(href), "
            ".product-miniature a[href*='.html']::attr(href)"
        ).getall()
        for href in dict.fromkeys(links):
            yield response.follow(href, callback=self.parse_product,
                                  meta={"category": category})

        next_page = response.css(
            "link[rel=next]::attr(href), a.next::attr(href)"
        ).get()
        if next_page:
            yield response.follow(next_page, callback=self.parse_listing,
                                  meta={"category": category,
                                        "page": response.meta.get("page", 1) + 1})

    def parse_product(self, response):
        ld = _ld_product(response.text)
        title = (
            response.css("h1[itemprop=name]::text, h1::text").get() or ""
        ).strip()
        price_text = response.css("[itemprop=price]::attr(content)").get()
        price = parse_price_tnd(price_text)
        if price is None and ld:
            price = parse_price_tnd(ld.get("offers", {}).get("price"))
        price_attr = response.css("[itemprop=price]::attr(content)").get("")

        old_text = response.css(".regular-price::text, .old-price::text").get()

        avail_ld = ""
        if ld:
            avail_ld = ld.get("offers", {}).get("availability", "") or ""
        avail_text = " ".join(response.css(
            "#product-availability::text, .product-availability::text, "
            ".product-quantities ::text, .add-to-cart ::text"
        ).getall())
        body_avail = response.css("body::attr(class)").get() or ""
        if "out_of_stock" in body_avail or "product-out-of-stock" in body_avail:
            stock = "out"
        elif "InStock" in avail_ld or _in_signals(avail_text):
            stock = "in"
        elif "OutOfStock" in avail_ld:
            stock = "out"
        elif re.search(r"précommande|precommande|sur commande", avail_text, re.I):
            stock = "preorder"
        else:
            stock = "unknown"

        brand = (
            response.css("a.tvproduct-brand img::attr(alt), "
                         "a.tvproduct-brand::attr(title)").get() or ""
        ).strip()
        if not brand and ld and ld.get("brand"):
            name = ld["brand"].get("name") if isinstance(ld["brand"], dict) else None
            brand = name or ""

        image = response.css("img.js-qv-product-cover::attr(src)").get()

        url = response.url.split("?")[0].split("#")[0]
        if (price is None or price == 0) and stock == "unknown":
            stock = "out"

        yield OfferItem(
            store_slug="spacenet",
            url=url,
            title_raw=title,
            brand=brand,
            price_tnd=price,
            old_price_tnd=parse_price_tnd(old_text),
            stock_status=stock,
            image_url=urljoin(response.url, image) if image else None,
            category_hint=response.meta.get("category"),
        )


def _in_signals(text):
    import re as _re
    return bool(_re.search(r"en stock|disponible|ajouter au panier|add to cart", text, _re.I)) \
        and not _re.search(r"rupture|épuisé|indisponible|hors stock", text, _re.I)
