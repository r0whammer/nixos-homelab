import unittest

from modules.services.ops import parse_review_path, request_host


class ReviewPath(unittest.TestCase):
    def test_list_and_exact_id(self):
        self.assertEqual(parse_review_path("/server"), ("list", None))
        self.assertEqual(parse_review_path("/server/"), ("list", None))
        key = "a" * 32
        self.assertEqual(parse_review_path("/server/" + key), ("review", key))
        self.assertEqual(parse_review_path("/server/" + key + "?x=1"), ("review", key))

    def test_chat_punctuation_and_slash(self):
        key = "b" * 32
        for path in ("/server/" + key + ")", "/server/" + key + ")**", "/server/" + key + "/",
                     "/server/" + key + ")."):
            self.assertEqual(parse_review_path(path), ("review", key), path)

    def test_rejects_short_or_extended_ids(self):
        self.assertEqual(parse_review_path("/server/abcd"), (None, None))
        self.assertEqual(parse_review_path("/server/" + "c" * 33), (None, None))
        self.assertEqual(parse_review_path("/server/" + "d" * 32 + "/extra"), (None, None))

    def test_host_strips_default_https_port(self):
        self.assertEqual(request_host("trent.hermes.home.arpa:443"), "trent.hermes.home.arpa")
        self.assertEqual(request_host("trent.hermes.home.arpa"), "trent.hermes.home.arpa")
