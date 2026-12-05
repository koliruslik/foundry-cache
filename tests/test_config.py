import unittest
from foundry_cache import origin, render, DEFAULT


class ConfigTests(unittest.TestCase):
    def test_origin(self):
        self.assertEqual(origin("http://192.0.2.1/"), "http://192.0.2.1:80")

    def test_invalid(self):
        for url in [
            "https://192.0.2.1",
            "http://user@192.0.2.1",
            "http://192.0.2.1/assets/",
            "http://192.0.2.1:0",
        ]:
            with self.subTest(url=url), self.assertRaises(ValueError):
                origin(url)

    def test_two_servers(self):
        squid, pac = render(
            dict(DEFAULT, servers=["http://192.0.2.1:30000", "http://192.0.2.2:40000"])
        )
        self.assertIn("http_access allow plain host0 port0 assets0 methods", squid)
        self.assertIn("http_access allow plain host1 port1 assets1 methods", squid)
        self.assertIn("http_access deny all", squid)
        self.assertNotIn("ignore-no-store", squid)
        self.assertIn("192.0.2.2", pac)

    def test_empty(self):
        squid, pac = render(DEFAULT)
        self.assertNotIn("http_access allow", squid)
        self.assertIn("var servers = []", pac)

    def test_quota(self):
        with self.assertRaises(ValueError):
            render(dict(DEFAULT, quota_mib=1))
