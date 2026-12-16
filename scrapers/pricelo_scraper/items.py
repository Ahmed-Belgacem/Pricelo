import scrapy


class OfferItem(scrapy.Item):
    store_slug = scrapy.Field()      # tunisianet | scoopgaming
    url = scrapy.Field()
    title_raw = scrapy.Field()
    brand = scrapy.Field()
    price_tnd = scrapy.Field()       # float or None
    old_price_tnd = scrapy.Field()   # float or None
    stock_status = scrapy.Field()    # in | out | preorder | unknown
    image_url = scrapy.Field()
    category_hint = scrapy.Field()   # category slug from listing page, if known
    reference = scrapy.Field()       # store SKU/reference code (PrestaShop reference)

    # Incremental-diff spider markers (dropped by the pipeline):
    _offer_id = scrapy.Field()       # DB offer id (existing offer being re-checked)
    _catalog_only = scrapy.Field()   # True = catalog sighting, no upsert, just touch
