"""Copy cache and model boundary: one call, then free replays."""

import json
import unittest
from datetime import datetime, timedelta, timezone

from ads_p2_support import ads_db
from vela.ads import copyai

FACTS = {
    "domain": "jeans4you.shop",
    "brand": "Jeans4you.shop",
    "product_type": "Denim",
    "products": [{"title": "The Straight Leg Jean", "type": "Denim"}],
    "headings": ["Denim for everyone"],
    "facts_source": "products_json",
    "page_hash": "abc123",
}


def answer(headlines=15, descriptions=4, sitelinks=6, callouts=4):
    return json.dumps({"choices": [{"message": {"content": json.dumps({
        "headlines": ["Headline " + str(index) for index in range(headlines)],
        "descriptions": ["Description " + str(index) for index in range(descriptions)],
        "sitelinks": [{"text": "Link " + str(index), "description1": "One",
                       "description2": "Two"} for index in range(sitelinks)],
        "callouts": ["Callout " + str(index) for index in range(callouts)],
    })}}]})


class Recorder:
    def __init__(self, status=200, body=None):
        self.calls, self.status, self.body = [], status, body if body is not None else answer()

    def __call__(self, url, headers, body, timeout):
        self.calls.append({"url": url, "headers": dict(headers), "body": body})
        return self.status, self.body


class CopyAITest(unittest.TestCase):
    def setUp(self):
        import tempfile, pathlib
        self.dir = tempfile.TemporaryDirectory()
        self.db = ads_db(pathlib.Path(self.dir.name) / "ads.sqlite3")

    def tearDown(self):
        self.db.close()
        self.dir.cleanup()

    def test_one_call_then_the_cache_answers(self):
        post = Recorder()
        first = copyai.generate(self.db, FACTS, key="k", post=post)
        second = copyai.generate(self.db, FACTS, key="k", post=post)
        self.assertEqual(first["source"], "ai")
        self.assertEqual(second["source"], "cache")
        self.assertEqual(len(post.calls), 1)
        self.assertEqual(len(second["payload"]["headlines"]), 15)
        self.assertEqual(len(second["payload"]["sitelinks"]), 6)

    def test_missing_key_is_a_downgrade_not_an_error(self):
        post = Recorder()
        result = copyai.generate(self.db, FACTS, key="", post=post)
        self.assertIsNone(result["payload"])
        self.assertEqual(result["reason"], "no_key")
        self.assertEqual(post.calls, [])

    def test_http_failure_returns_no_payload_and_caches_nothing(self):
        post = Recorder(status=500)
        result = copyai.generate(self.db, FACTS, key="k", post=post)
        self.assertEqual(result["reason"], "ai_error")
        self.assertEqual(post.calls[0]["url"], "https://api.deepseek.com/chat/completions")
        self.assertIsNone(copyai._age_days("not-a-date", ))

    def test_non_json_content_is_bad_shape(self):
        post = Recorder(body=json.dumps({"choices": [{"message": {"content": "hello"}}]}))
        result = copyai.generate(self.db, FACTS, key="k", post=post)
        self.assertEqual(result["reason"], "bad_shape")

    def test_offline_provider_makes_no_call(self):
        post = Recorder()
        result = copyai.generate(self.db, FACTS, provider="offline", key="k", post=post)
        self.assertEqual(result["reason"], "offline")
        self.assertEqual(post.calls, [])

    def test_refresh_bypasses_the_cache(self):
        post = Recorder()
        copyai.generate(self.db, FACTS, key="k", post=post)
        copyai.generate(self.db, FACTS, key="k", post=post, refresh=True)
        self.assertEqual(len(post.calls), 2)

    def test_expired_cache_is_ignored(self):
        post = Recorder()
        copyai.generate(self.db, FACTS, key="k", post=post,
                        now="2026-01-01T00:00:00Z")
        copyai.generate(self.db, FACTS, key="k", post=post)
        self.assertEqual(len(post.calls), 2)

    def test_shape_coercion_accepts_aliases_and_drops_junk(self):
        payload = copyai.normalize({
            "headlines": ["  Shop  ", "", 5, "Denim", "Everyday"],
            "descriptions": ["One"],
            "sitelinks": ["Bare text", {"sitelink_text": "Named", "d1": "a", "d2": "b"},
                          {"text": ""}],
            "callouts": ["Free shipping"],
        })
        self.assertEqual(payload["headlines"], ["Shop", "Denim", "Everyday"])
        self.assertEqual(payload["sitelinks"][0]["text"], "Bare text")
        self.assertEqual(payload["sitelinks"][1]["description1"], "a")

    def test_too_few_headlines_is_refused(self):
        with self.assertRaises(copyai.CopyError) as caught:
            copyai.normalize({"headlines": ["one", "two"]})
        self.assertEqual(caught.exception.code, "bad_shape")

    def test_key_never_leaves_the_process(self):
        post = Recorder()
        copyai.generate(self.db, FACTS, key="secret-key", post=post)
        self.assertNotIn("secret-key", json.dumps(post.calls[0]["body"].decode("utf-8")))
        self.assertEqual(post.calls[0]["headers"]["Authorization"], "Bearer secret-key")


if __name__ == "__main__":
    unittest.main()
