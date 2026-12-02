"""Page facts: the structured product truth the copy layer writes from."""

import unittest

from ads_p2_support import ROOT  # noqa: F401 - puts src on sys.path
from vela.ads import pagefacts


PRODUCTS = (
    '{"products": ['
    '{"title": "The Straight Leg Jean", "product_type": "Denim"},'
    '{"title": "The Wide Leg Jean", "product_type": "Denim"},'
    '{"title": "Everyday Tee", "product_type": "Tops"}]}'
)
HTML_LD = (
    '<html><head><script type="application/ld+json">'
    '{"@context":"https://schema.org","@type":"Product","name":"Alpine Ring"}'
    '</script></head><body><h1>Wudu Ring</h1><h2>Handmade</h2></body></html>'
)
HTML_PLAIN = "<html><body><h1>Art Prints</h1><h2>Framed</h2><h3>About us</h3></body></html>"


def fetch_from(mapping, calls=None):
    def fetch(url, timeout=None, max_bytes=None):
        if calls is not None:
            calls.append(url)
        return mapping.get(url, (404, ""))
    return fetch


class PageFactsTest(unittest.TestCase):
    def setUp(self):
        self.link = "https://jeans4you.shop/VATHUD6740"
        self.products_url = "https://jeans4you.shop/products.json?limit=20"
        self.root_url = "https://jeans4you.shop/"

    def test_products_json_is_preferred(self):
        facts = pagefacts.read(self.link, brand="Jeans4you.shop",
                               fetch=fetch_from({self.products_url: (200, PRODUCTS)}))
        self.assertEqual(facts["facts_source"], "products_json")
        self.assertEqual(facts["product_type"], "Denim")
        self.assertEqual(len(facts["products"]), 3)
        self.assertEqual(facts["domain"], "jeans4you.shop")

    def test_products_json_404_falls_back_to_jsonld(self):
        facts = pagefacts.read(self.link, fetch=fetch_from({self.root_url: (200, HTML_LD)}))
        self.assertEqual(facts["facts_source"], "jsonld")
        self.assertEqual(facts["products"][0]["title"], "Alpine Ring")
        self.assertEqual(facts["product_type"], "Product")

    def test_headings_when_no_structured_product(self):
        facts = pagefacts.read(self.link, fetch=fetch_from({self.root_url: (200, HTML_PLAIN)}))
        self.assertEqual(facts["facts_source"], "headings")
        self.assertEqual(facts["headings"], ["Art Prints", "Framed", "About us"])

    def test_a_brand_fragment_never_becomes_the_product_type(self):
        facts = pagefacts.read(
            "https://artoramashop.com?dt_id=1", brand="Art-O-Rama Shop",
            keywords=[{"keyword": "artoramashop.com"}, {"keyword": "artoramashop"},
                      {"keyword": "art o rama"}, {"keyword": "art o rama t shirts"}],
            fetch=fetch_from({}))
        self.assertEqual(facts["product_type"], "Shirts")
        self.assertNotEqual(facts["product_type"].casefold(), "rama")

    def test_keywords_are_the_last_resort(self):
        facts = pagefacts.read(self.link, brand="Nord Supply",
                               keywords=[{"keyword": "womens boots"},
                                         {"keyword": "mens boots"},
                                         {"keyword": "leather boots"}],
                               fetch=fetch_from({}))
        self.assertEqual(facts["facts_source"], "keywords")
        self.assertEqual(facts["product_type"], "Boots")
        self.assertEqual(facts["products"], [])

    def test_unreadable_page_never_raises(self):
        facts = pagefacts.read(self.link, brand="X", fetch=fetch_from({}))
        self.assertEqual(facts["facts_source"], "none")
        self.assertEqual(facts["product_type"], "Product")

    def test_relative_or_empty_link_is_rejected(self):
        with self.assertRaises(pagefacts.PageFactsError) as caught:
            pagefacts.read("jeans4you.shop/VATHUD6740")
        self.assertEqual(caught.exception.code, "invalid_link")

    def test_hash_is_stable_and_content_sensitive(self):
        first = pagefacts.read(self.link, fetch=fetch_from({self.products_url: (200, PRODUCTS)}))
        second = pagefacts.read(self.link, fetch=fetch_from({self.products_url: (200, PRODUCTS)}))
        self.assertEqual(first["page_hash"], second["page_hash"])
        changed = pagefacts.read(self.link, fetch=fetch_from(
            {self.products_url: (200, PRODUCTS.replace("Everyday Tee", "Everyday Vest"))}))
        self.assertNotEqual(first["page_hash"], changed["page_hash"])

    def test_brand_words_do_not_become_the_product_type(self):
        facts = pagefacts.read(
            self.link, brand="Art-O-Rama Shop",
            fetch=fetch_from({self.products_url: (200,
                '{"products": [{"title": "Print", "product_type": "Art-O-Rama"}]}')}))
        self.assertEqual(facts["product_type"], "Product")

    def test_every_fetch_is_https_and_bounded(self):
        calls = []
        pagefacts.read(self.link, fetch=fetch_from({}, calls=calls))
        self.assertTrue(all(url.startswith("https://jeans4you.shop/") for url in calls))
        self.assertEqual(calls[0], self.products_url)


if __name__ == "__main__":
    unittest.main()
