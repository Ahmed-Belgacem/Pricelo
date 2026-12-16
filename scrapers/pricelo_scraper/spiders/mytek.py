"""Mytek spider (Magento-based custom storefront, www.mytek.tn).

Listing pages render products inline as <div data-id=...> blocks carrying
    data-url, data-name, data-sku, data-price, data-final-price,
    data-image (and a lazily-loaded image tag nearby).
Pagination: ?p=N (seen "?p=2..&p=11", 8/N visible per page, 481 products in
pc-portable). Availability is read from the listing block's own text
("en stock" / "rupture" / "arrivage").

Strategy: crawl the gaming/tech categories, follow every p=N page, emit
OfferItem from the inline product data — no per-product detail fetch needed.
"""
import re

import scrapy
from urllib.parse import urljoin

from ..items import OfferItem
from ..utils import parse_price_tnd

CATEGORIES = [
    "https://www.mytek.tn/informatique/ordinateurs-portables/pc-portable.html",
    "https://www.mytek.tn/informatique/ordinateurs-portables/pc-gamer.html",
    "https://www.mytek.tn/informatique/ordinateurs-portables/pc-portable-pro.html",
    "https://www.mytek.tn/informatique/ordinateurs-portables/mac.html",
    "https://www.mytek.tn/informatique/ordinateurs-portables/ultrabook.html",
    "https://www.mytek.tn/informatique/ordinateur-de-bureau/pc-de-bureau.html",
    "https://www.mytek.tn/informatique/ordinateur-de-bureau/ordinateur-gamer.html",
    "https://www.mytek.tn/informatique/ordinateur-de-bureau/ecran.html",
    "https://www.mytek.tn/informatique/gaming.html",
    "https://www.mytek.tn/informatique/gaming/cartes-graphiques.html",
    "https://www.mytek.tn/informatique/gaming/processeurs.html",
    "https://www.mytek.tn/informatique/gaming/memoire.html",
    "https://www.mytek.tn/informatique/gaming/ssd.html",
    "https://www.mytek.tn/informatique/gaming/boitier.html",
    "https://www.mytek.tn/informatique/gaming/refroidissement.html",
    "https://www.mytek.tn/informatique/gaming/alimentation.html",
    "https://www.mytek.tn/informatique/peripheriques-accessoires/clavier-souris/clavier-souris.html",
    "https://www.mytek.tn/informatique/peripheriques-accessoires/clavier-souris/souris.html",
    "https://www.mytek.tn/informatique/peripheriques-accessoires/clavier-souris/clavier.html",
    "https://www.mytek.tn/informatique/peripheriques-accessoires/tapis-gaming.html",
    "https://www.mytek.tn/informatique/peripheriques-accessoires/casque.html",
    "https://www.mytek.tn/informatique/peripheriques-accessoires/chaise-gaming.html",
]


class MytekSpider(scrapy.Spider):
    name = "mytek"
    allowed_domains = ["mytek.tn", "www.mytek.tn"]
    custom_settings = {
        "DOWNLOAD_DELAY": 0.8,
        "CONCURRENT_REQUESTS_PER_DOMAIN": 6,
        "ROBOTSTXT_OBEY": False,
        "RETRY_TIMES": 3,
        "DOWNLOAD_TIMEOUT": 45,
    }

    def start_requests(self):
        for url in CATEGORIES:
            yield scrapy.Request(url, callback=self.parse_listing,
                                 meta={"category": url, "page": 1})

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._page_urls = set()

    async def start(self):
        for req in self.start_requests():
            yield req

    def parse_listing(self, response):
        category = response.meta["category"]
        # Product blocks: <div data-id="70999" data-name="..." data-url="..."
        #   data-sku="..." data-price="1549" data-final-price="1549"
        #   data-image="/p/c/...jpg">
        blocks = response.xpath("//div[@data-url]").getall()
        for block in blocks:
            data = re.search(
                r'data-(url|name|sku|price|final-price|image)="([^"]*)"', block
            )
            ids = dict(re.findall(r'data-(url|name|sku|price|final-price|image)="([^"]*)"', block))
            url = ids.get("url", "")
            name = ids.get("name", "")
            if not url:
                continue
            price_txt = ids.get("final-price") or ids.get("price")
            price = parse_price_tnd(price_txt)
            stock = "unknown"
            low = block.lower()
            if re.search(r"en[ _-]?stock|disponible|ajouter au panier", low) \
               and not re.search(r"rupture|épuisé|indisponible|hors[ _-]?stock", low):
                stock = "in"
            elif re.search(r"rupture|épuisé|indisponible|hors[ _-]?stock", low):
                stock = "out"
            elif re.search(r"pr[éè]?commande|arrivage|pr[éè]?vue", low):
                stock = "preorder"
            image = ids.get("image")
            if image and image.startswith("/"):
                image = urljoin(response.url, image)

            title = re.sub(r"\s+", " ", name).strip()
            if not title:
                tm = re.search(r"<h[23][^>]*>([^<]+)", block)
                title = re.sub(r"\s+", " ", tm.group(1)).strip() if tm else ""
            if not title:
                # No name anywhere — an empty title poisons matching (every
                # such offer would merge into one junk canonical).
                continue

            yield OfferItem(
                store_slug="mytek",
                url=url,
                title_raw=title,
                brand="",
                price_tnd=price,
                old_price_tnd=None,
                stock_status=stock,
                image_url=image,
                category_hint=category,
                reference=(ids.get("sku") or None),
            )

        # Pagination: the listing embeds links to every p=N page (through
        # filter links like ?categoryId=38&amp;p=11). Collect them all on the
        # first page and schedule every page once, preserving categoryId.
        if response.meta.get("page", 1) == 1:
            for href in response.xpath("//a[contains(@href, '.html')]/@href").getall():
                m = re.search(r"[?&]p=(\d+)", href)
                if not m or int(m.group(1)) < 2:
                    continue
                key = re.sub(r"\s+", " ", href).strip()
                if key not in self._page_urls:
                    self._page_urls.add(key)
                    yield response.follow(key, callback=self.parse_listing,
                                          meta={"category": category, "page": int(m.group(1))})