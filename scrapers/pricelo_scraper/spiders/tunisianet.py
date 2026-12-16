"""Tunisianet spider (PrestaShop).

Strategy P0: crawl GPU-relevant categories first (gaming-first scope), then
expand. Pagination: ?page=N. Listing cards link to detail pages where the
reliable price + availability live.
"""
import scrapy
from urllib.parse import urljoin

from ..items import OfferItem
from ..utils import parse_price_tnd, classify_stock

# Gaming-first P0 categories (expand later to full sitemap)
CATEGORIES = [
    "https://www.tunisianet.com.tn/410-carte-graphique-tunisie",
    "https://www.tunisianet.com.tn/421-processeur",
    "https://www.tunisianet.com.tn/681-pc-portable-gamer",
    "https://www.tunisianet.com.tn/682-pc-de-bureau-gamer",
    "https://www.tunisianet.com.tn/667-ecran-pc-tunisie",
]


class TunisianetSpider(scrapy.Spider):
    name = "tunisianet"
    allowed_domains = ["tunisianet.com.tn"]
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
        # PrestaShop product cards: article.product-miniature a.product-thumbnail / h2 a
        links = response.css(
            "article.product-miniature a.product-thumbnail::attr(href), "
            "article.product-miniature h2 a::attr(href), "
            ".product_list a.product_img_link::attr(href)"
        ).getall()
        for href in dict.fromkeys(links):  # dedupe, keep order
            yield response.follow(href, callback=self.parse_product,
                                  meta={"category": category})

        # Pagination: ?page=N (PrestaShop). Follow next page link if present.
        next_page = response.css(
            "a.next::attr(href), link[rel=next]::attr(href)"
        ).get()
        if next_page:
            yield response.follow(next_page, callback=self.parse_listing,
                                  meta={"category": category,
                                        "page": response.meta.get("page", 1) + 1})

    def parse_product(self, response):
        title = (
            response.css("h1[itemprop=name]::text, h1.product-name::text, h1::text").get()
            or ""
        ).strip()
        price_text = (
            response.css("[itemprop=price]::attr(content)").get()
            or response.css(".current-price span::text, .price::text").get()
        )
        old_text = response.css(".regular-price::text, .old-price::text").get()
        avail = " ".join(response.css(
            "#product-availability::text, .product-availability::text, "
            "[itemprop=availability]::attr(href), "
            "[itemprop=availability]::attr(content), "
            ".product-quantities ::text"
        ).getall())
        button = " ".join(response.css("#add-to-cart-or-refresh ::text").getall())
        image = (
            response.css("[itemprop=image]::attr(content)").get()
            or response.css(".product-cover img::attr(src), #product img::attr(src)").get()
        )
        brand = (
            response.css("[itemprop=brand] [itemprop=name]::attr(content)").get()
            or response.css("[itemprop=brand]::attr(content)").get()
            or ""
        ).strip()
        reference = (
            response.css(".product-reference span[itemprop=sku] h2::text").get()
            or response.css(".product-reference span[itemprop=sku]::text").get()
            or response.css(".product-reference::text").get()
            or ""
        ).strip()

        price = parse_price_tnd(price_text)
        stock = classify_stock(title and "", avail, button, response.text[:2000] if price == 0 else "")
        # PrestaShop embeds availability; button text is the strongest signal
        if price == 0 or price is None:
            # 0 DT typically = unpriced/hidden → treat as out/unknown, keep row for tracking
            if stock == "unknown":
                stock = "out"

        yield OfferItem(
            store_slug="tunisianet",
            url=response.url.split("?")[0].split("#")[0],
            title_raw=title,
            brand=brand,
            price_tnd=price,
            old_price_tnd=parse_price_tnd(old_text),
            stock_status=stock,
            image_url=urljoin(response.url, image) if image else None,
            category_hint=response.meta.get("category"),
            reference=reference or None,
        )
