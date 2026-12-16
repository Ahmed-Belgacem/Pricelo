"""Scoop Gaming spider (PrestaShop, same family as Tunisianet).

P0 gaming-first categories. Selectors mirror Tunisianet with Scoop-specific
fallbacks (tvcms theme classes).
"""
import scrapy
from urllib.parse import urljoin

from ..items import OfferItem
from ..utils import parse_price_tnd, classify_stock

CATEGORIES = [
    "https://www.scoopgaming.com.tn/90-composants-pc",
    "https://www.scoopgaming.com.tn/56-pc-gamer",
    "https://www.scoopgaming.com.tn/62-pc-portable-gamer",
    "https://www.scoopgaming.com.tn/58-ecrans-gaming",
    "https://www.scoopgaming.com.tn/84-accessoires-pc",
]


class ScoopgamingSpider(scrapy.Spider):
    name = "scoopgaming"
    allowed_domains = ["scoopgaming.com.tn"]
    custom_settings = {"DOWNLOAD_DELAY": 1.0, "CONCURRENT_REQUESTS_PER_DOMAIN": 4}

    def start_requests(self):
        for url in CATEGORIES:
            yield scrapy.Request(url, callback=self.parse_listing,
                                 meta={"category": url, "page": 1})

    async def start(self):
        # Scrapy >= 2.13 entry point; delegate to start_requests for compat
        for req in self.start_requests():
            yield req

    def parse_listing(self, response):
        category = response.meta["category"]
        links = response.css(
            "article.product-miniature a.product-thumbnail::attr(href), "
            "article.product-miniature h3 a::attr(href), "
            "article.product-miniature h2 a::attr(href), "
            ".product-title a::attr(href)"
        ).getall()
        for href in dict.fromkeys(links):
            yield response.follow(href, callback=self.parse_product,
                                  meta={"category": category})

        next_page = response.css(
            "a.next::attr(href), link[rel=next]::attr(href)"
        ).get()
        if next_page:
            yield response.follow(next_page, callback=self.parse_listing,
                                  meta={"category": category,
                                        "page": response.meta.get("page", 1) + 1})

    def parse_product(self, response):
        title = (
            response.css("h1[itemprop=name]::text, h1::text").get() or ""
        ).strip()
        price_text = (
            response.css("[itemprop=price]::attr(content)").get()
            or response.css(".current-price span::text, .price::text").get()
        )
        old_text = response.css(".regular-price::text, .old-price::text").get()
        avail = " ".join(response.css(
            "#product-availability::text, .product-availability::text, "
            "[itemprop=availability]::attr(href), "
            ".product-quantities ::text"
        ).getall())
        button = " ".join(response.css(
            "#add-to-cart-or-refresh ::text, .add-to-cart ::text").getall())
        image = (
            response.css("[itemprop=image]::attr(content)").get()
            or response.css(".product-cover img::attr(src)").get()
        )
        brand = (
            response.css(
                "a.tvproduct-brand img::attr(alt), "
                "a.tvproduct-brand::attr(title), "
                ".tvcms-product-brand-logo a::attr(title), "
                "[itemprop=brand] [itemprop=name]::attr(content)"
            ).get()
            or ""
        ).strip()

        price = parse_price_tnd(price_text)
        stock = classify_stock(avail, button)
        if (price == 0 or price is None) and stock == "unknown":
            stock = "out"

        yield OfferItem(
            store_slug="scoopgaming",
            url=response.url.split("?")[0].split("#")[0],
            title_raw=title,
            brand=brand,
            price_tnd=price,
            old_price_tnd=parse_price_tnd(old_text),
            stock_status=stock,
            image_url=urljoin(response.url, image) if image else None,
            category_hint=response.meta.get("category"),
        )
