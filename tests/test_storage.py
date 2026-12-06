import json
import tempfile
import unittest
from unittest.mock import patch

from foundrycache.config import DEFAULT, allowed_url, origin, validate
from foundrycache.generation import render
from foundrycache.storage import Store


class RegistryTests(unittest.TestCase):
    def test_dns_and_default_port_normalization(self):
        self.assertEqual(origin("http://Foundry.Example/"), "http://foundry.example:80")

    def test_defaults_are_independent(self):
        first = validate({})
        first["servers"].append("http://192.0.2.1")
        self.assertEqual(validate({})["servers"], [])
        self.assertEqual(DEFAULT["servers"], [])

    def test_injection_and_traversal_rejected(self):
        for url in [
            "http://example.com\nhttp_access allow all",
            "http://x:0",
            "http://x:",
            "http://x\\y",
            "http://user@x",
            "http://x/%0a",
        ]:
            with self.subTest(url=url), self.assertRaises(ValueError):
                origin(url)
        for path in ["/", "/../assets/", "/assets/*", "/assets/%0a/", "/assets/\n/"]:
            with self.subTest(path=path), self.assertRaises(ValueError):
                validate({"servers": [{"origin": "http://x", "paths": [path]}]})

    def test_schema_rejects_ambiguous_values(self):
        for change in [
            {"quota_mib": True},
            {"proxy_port": "3128"},
            {"backend": "other"},
            {"unknown": 1},
            {"servers": "http://x"},
            {"proxy_port": 8089},
            {"pac_port": 80},
        ]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate(change)

    def test_asset_scope(self):
        c = {"servers": [{"origin": "http://x", "paths": ["/assets/", "/media/"]}]}
        self.assertTrue(allowed_url(c, "http://x/media/map.webp?q=1"))
        for url in [
            "http://other/assets/x",
            "https://x/assets/x",
            "http://x/api",
            "http://x/assets/../private/x",
            "http://x/assets/%2e%2e/private",
            "http://user@x/assets/x",
        ]:
            with self.subTest(url=url):
                self.assertFalse(allowed_url(c, url))

    def test_generation_is_consistent_and_conservative(self):
        c = {"servers": [{"origin": "http://x:30000", "paths": ["/media/"]}]}
        squid, pac = render(c)
        self.assertIn("acl plain proto HTTP", squid)
        self.assertIn("acl host0 dstdomain -n x", squid)
        self.assertIn("^/media/", squid)
        self.assertIn('"/media/"', pac)
        self.assertIn(
            "store_miss deny session !public_response !revalidated_response", squid
        )
        self.assertIn(
            "send_hit deny session !public_response !revalidated_response", squid
        )
        self.assertNotIn("ignore-no-store", squid)
        self.assertNotIn("%ru", squid)
        self.assertIn("s.port === 80", pac)


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = Store(self.temp.name)

    def test_restart_loads_committed_generation(self):
        c = self.store.save({"servers": ["http://192.0.2.1"]})
        self.assertEqual(Store(self.temp.name).load(), c)
        self.assertTrue((self.store.generation() / "proxy.pac").is_file())

    def test_validator_failure_preserves_previous_configuration(self):
        self.store.save({})
        before = self.store.state()

        def fail(config, folder):
            raise ValueError("Invalid Squid configuration")

        with self.assertRaises(ValueError):
            self.store.save({"servers": ["http://x"]}, validator=fail)
        self.assertEqual(self.store.state(), before)
        self.assertEqual(len(list((self.store.root / "generations").iterdir())), 1)

    def test_pointer_write_failure_rolls_back(self):
        self.store.save({})
        before = self.store.state()
        from foundrycache import storage

        actual = storage.atomic

        def fail_pointer(path, text):
            if path.name == "current.json":
                raise OSError("disk full")
            actual(path, text)

        with patch.object(storage, "atomic", side_effect=fail_pointer):
            with self.assertRaises(OSError):
                self.store.save({"servers": ["http://x"]})
        self.assertEqual(self.store.state(), before)

    def test_concurrent_configuration_change_is_detected(self):
        before = self.store.state()
        self.store.save({})
        with self.assertRaises(ValueError):
            self.store.save({"servers": ["http://x"]}, expected=before)

    def test_corrupt_generation_cannot_escape_root(self):
        (self.store.root / "current.json").write_text(
            json.dumps({"generation": "../outside", "config": {}})
        )
        with self.assertRaises(ValueError):
            self.store.load()

    def test_lock_excludes_other_writers(self):
        with self.store.lock():
            with self.assertRaises(ValueError):
                self.store.save({})
