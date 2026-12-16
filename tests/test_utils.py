import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scrapers"))

from pricelo_scraper.spiders.megapc import _catalog_price, _catalog_stock, _product_url
from pricelo_scraper.utils import parse_price_tnd, classify_stock


class TestMegapcDiffHelpers(unittest.TestCase):
    def test_catalog_promo_price(self):
        self.assertEqual(_catalog_price({"price": 2899, "prixEnPromo": 2699}),
                         (2699.0, 2899.0))

    def test_catalog_no_promo(self):
        self.assertEqual(_catalog_price({"price": 2899, "prixEnPromo": None}),
                         (2899.0, None))

    def test_catalog_promo_not_lower_ignored(self):
        self.assertEqual(_catalog_price({"price": 100, "prixEnPromo": 120}),
                         (100.0, None))

    def test_catalog_stock_map(self):
        self.assertEqual(_catalog_stock({"stock": 3, "enArrivage": False}), "in")
        self.assertEqual(_catalog_stock({"stock": 0, "enArrivage": True}), "preorder")
        self.assertEqual(_catalog_stock({"stock": 0, "enArrivage": False}), "out")
        self.assertEqual(_catalog_stock({"stock": None, "enArrivage": None}), "out")

    def test_product_url_normalized(self):
        self.assertEqual(_product_url({"lien": "pc-gamer-x?utm=1"}),
                         "https://megapc.tn/shop/product/pc-gamer-x")


class TestParsePrice(unittest.TestCase):
    def test_simple(self):
        self.assertEqual(parse_price_tnd("1 759 DT"), 1759.0)

    def test_tnd_decimals(self):
        self.assertAlmostEqual(parse_price_tnd("10 999,000 TND"), 10999.0)

    def test_thin_spaces(self):
        self.assertAlmostEqual(parse_price_tnd("3\u202f685,000 TND"), 3685.0)

    def test_zero_kept(self):
        # 0 DT = unpriced marker on some stores; pipeline decides, not parser
        self.assertEqual(parse_price_tnd("0 DT"), 0.0)

    def test_none(self):
        self.assertIsNone(parse_price_tnd(None))
        self.assertIsNone(parse_price_tnd(""))


class TestStock(unittest.TestCase):
    def test_in(self):
        self.assertEqual(classify_stock("En stock", "Ajouter au panier"), "in")

    def test_out(self):
        self.assertEqual(classify_stock("Rupture de stock"), "out")

    def test_preorder(self):
        self.assertEqual(classify_stock("En arrivage"), "preorder")
        self.assertEqual(classify_stock("Dans 10 Jours"), "preorder")

    def test_unknown(self):
        self.assertEqual(classify_stock(""), "unknown")


if __name__ == "__main__":
    unittest.main()
