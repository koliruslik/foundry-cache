import contextlib
import hashlib
import http.client
import io
import json
from pathlib import Path
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch

from foundrycache.backends import check_ports, claim_cache
from foundrycache.cli import main
from foundrycache.diagnostics import statistics
from foundrycache.native import verify_digest
from foundrycache.runtime import PacServer, health, owner
from foundrycache.storage import Store


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = Store(self.temp.name)
        for target, value in (
            ("foundrycache.runtime.health", None),
            ("foundrycache.runtime.port_open", False),
        ):
            mock = patch(target, return_value=value)
            mock.start()
            self.addCleanup(mock.stop)

    def call(self, *args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = main(["--home", self.temp.name, *args])
        return code, output.getvalue()

    def test_add_duplicate_and_multiple_origins(self):
        self.call("add", "http://Example.com", "--name", "Campaign")
        self.call("add", "http://example.com:80", "--path", "/media/")
        self.call("add", "http://192.0.2.1:30000")
        servers = self.store.load()["servers"]
        self.assertEqual(len(servers), 2)
        self.assertEqual(servers[1]["name"], "Campaign")
        self.assertEqual(servers[1]["paths"], ["/assets/", "/media/"])
        self.call("remove", "http://example.com")
        self.assertEqual(len(self.store.load()["servers"]), 1)

    def test_follow_logs_does_not_hold_lifecycle_lock(self):
        def read_logs(*args):
            with self.store.lock(".operation.lock"):
                return 0

        with patch("foundrycache.cli.owner", return_value={"id": "synthetic"}):
            with patch("foundrycache.cli.Backend.logs", side_effect=read_logs):
                self.assertEqual(self.call("logs", "--follow")[0], 0)

    def test_invalid_change_leaves_config_unchanged(self):
        self.call("add", "http://x")
        previous = self.store.state()
        with self.assertRaises(ValueError):
            self.call("config", "--proxy-port", "80")
        self.assertEqual(previous, self.store.state())

    def test_size_option_and_native_cache_directory(self):
        path = Path(self.temp.name) / "alternate"
        self.call("config", "--max-size", "50GB", "--cache-dir", str(path))
        self.assertEqual(self.store.load()["quota_mib"], 51200)
        self.assertEqual(self.store.load()["cache_dir"], str(path.resolve()))

    def test_clear_requires_confirmation(self):
        self.store.save({})
        identity = owner(self.store, create=True)
        cache = claim_cache(self.store, self.store.load(), identity)
        sentinel = cache / "keep"
        sentinel.write_text("private cached asset")
        self.call("clear")
        self.assertTrue(sentinel.exists())

    def test_foreign_cache_is_never_adopted(self):
        self.store.save({})
        identity = owner(self.store, create=True)
        path = self.store.root / "cache"
        path.mkdir()
        (path / "existing").write_text("user data")
        with self.assertRaises(ValueError):
            claim_cache(self.store, self.store.load(), identity)
        self.assertTrue((path / "existing").exists())

    def test_cache_binary_change_requires_explicit_clear(self):
        self.store.save({})
        identity = owner(self.store, create=True)
        claim_cache(self.store, self.store.load(), identity)
        changed = self.store.load()
        changed["squid_bin"] = str(self.store.root / "different-squid.exe")
        with self.assertRaises(ValueError):
            claim_cache(self.store, changed, identity)
        self.assertTrue(
            claim_cache(self.store, changed, identity, for_clear=True).exists()
        )

    def test_another_owner_cannot_clear_cache(self):
        self.store.save({})
        identity = owner(self.store, create=True)
        claim_cache(self.store, self.store.load(), identity)
        with self.assertRaises(ValueError):
            claim_cache(self.store, self.store.load(), {"id": "other"}, for_clear=True)

    def test_uninstall_preserves_cache_and_config(self):
        self.store.save({})
        identity = owner(self.store, create=True)
        cache = claim_cache(self.store, self.store.load(), identity)
        (cache / "keep").write_text("asset")
        (self.store.root / "installed.json").write_text(
            json.dumps({"id": identity["id"], "backend": "native"})
        )
        self.call("uninstall", "--confirm")
        self.assertTrue((cache / "keep").exists())
        self.assertTrue((self.store.root / "current.json").exists())
        self.assertFalse((self.store.root / "installed.json").exists())

    def test_conflicting_port_is_detected_without_subprocess(self):
        with socket.socket() as occupied:
            occupied.bind(("127.0.0.1", 0))
            occupied.listen()
            c = self.store.load()
            c["proxy_port"] = occupied.getsockname()[1]
            with self.assertRaises(ValueError):
                check_ports(c)

    def test_backend_failure_rolls_back_server_add(self):
        self.store.save({})
        identity = owner(self.store, create=True)
        (self.store.root / "installed.json").write_text(
            json.dumps({"id": identity["id"], "backend": "native"})
        )
        before = self.store.state()
        with patch(
            "foundrycache.cli.Backend.validate", side_effect=ValueError("parse failure")
        ):
            with self.assertRaises(ValueError):
                self.call("add", "http://x")
        self.assertEqual(self.store.state(), before)


class PacTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = Store(self.temp.name)
        with socket.socket() as reserve:
            reserve.bind(("127.0.0.1", 0))
            port = reserve.getsockname()[1]
        self.store.save({"pac_port": port, "servers": ["http://example.com"]})
        self.identity = owner(self.store, create=True)
        self.server = PacServer(self.store, ready=lambda: True)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.close)

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def request(self, path, method="GET", headers=None):
        connection = http.client.HTTPConnection(
            "127.0.0.1", self.server.server_port, timeout=3
        )
        try:
            connection.request(method, path, headers=headers or {})
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            connection.close()

    def test_pac_content_type_and_health(self):
        code, headers, body = self.request("/proxy.pac")
        self.assertEqual(code, 200)
        self.assertEqual(headers["Content-Type"], "application/x-ns-proxy-autoconfig")
        self.assertIn(b"example.com", body)
        code, _, body = self.request("/health")
        self.assertEqual(json.loads(body)["id"], self.identity["id"])
        self.assertIsNotNone(health(self.store))

    def test_impostor_cannot_prove_installation_ownership(self):
        with patch(
            "foundrycache.runtime.request",
            return_value={"id": self.identity["id"], "proof": "forged"},
        ):
            self.assertIsNone(health(self.store))

    def test_no_arbitrary_file_access(self):
        for path in ["/", "/../current.json", "/owner.json", "/proxy.pac?anything"]:
            with self.subTest(path=path):
                self.assertEqual(self.request(path)[0], 404)

    def test_untrusted_host_and_origin_denied(self):
        self.assertEqual(
            self.request("/health", headers={"Host": "evil.example"})[0], 403
        )
        self.assertEqual(
            self.request("/proxy.pac", headers={"Origin": "http://evil.example"})[0],
            403,
        )

    def test_control_requires_secret_and_rejects_cross_origin(self):
        self.assertEqual(self.request("/control/stop", "POST")[0], 403)
        self.assertFalse(self.server.stop_event.is_set())
        headers = {
            "X-Foundry-Token": self.identity["token"],
            "Origin": "http://evil.example",
        }
        self.assertEqual(self.request("/control/stop", "POST", headers)[0], 403)
        headers.pop("Origin")
        self.assertEqual(self.request("/control/stop", "POST", headers)[0], 200)
        self.assertTrue(self.server.stop_event.is_set())

    def test_new_generation_is_served_without_file_system_exposure(self):
        self.store.save(
            {"pac_port": self.server.server_port, "servers": ["http://other.example"]}
        )
        self.assertIn(b"other.example", self.request("/proxy.pac")[2])


class MetricsAndIntegrityTests(unittest.TestCase):
    def test_savings_are_not_fabricated(self):
        result = statistics(
            "1.000 TCP_MISS/200 1000 GET\n2.000 TCP_REFRESH_UNMODIFIED/200 1000 GET\n"
        )
        self.assertEqual(result["cache_hits"], 1)
        self.assertEqual(result["revalidations"], 1)
        self.assertEqual(result["bytes_delivered"], 2000)
        self.assertIsNone(result["upstream_bytes"])
        self.assertIsNone(result["estimated_traffic_saved"])

    def test_installer_tampering_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "squid.msi"
            path.write_bytes(b"synthetic package")
            verify_digest(path, hashlib.sha256(path.read_bytes()).hexdigest())
            with self.assertRaises(ValueError):
                verify_digest(path, "0" * 64)
