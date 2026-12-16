BOT_NAME = "pricelo_scraper"

SPIDER_MODULES = ["pricelo_scraper.spiders"]
NEWSPIDER_MODULE = "pricelo_scraper.spiders"

ROBOTSTXT_OBEY = True
DOWNLOAD_DELAY = 1.0
CONCURRENT_REQUESTS_PER_DOMAIN = 4
AUTOTHROTTLE_ENABLED = True
AUTOTHROTTLE_START_DELAY = 1.0
AUTOTHROTTLE_MAX_DELAY = 10.0

USER_AGENT = "PriceloBot/0.1 (+https://pricelo.tn/bot; contact: contact@pricelo.tn)"

FEED_EXPORT_ENCODING = "utf-8"
LOG_LEVEL = "INFO"

# Save to Postgres via pipeline; JSONL fallback for debugging
ITEM_PIPELINES = {
    "pricelo_scraper.pipelines.PostgresPipeline": 300,
}

# Per-spider overrides live in each spider (allowed domains, delays).
