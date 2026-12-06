"""Opt-in real Squid protocol tests. No production installation is used."""

from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import http.client
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest

from foundrycache.config import DEFAULT
from foundrycache.storage import Store


@unittest.skipUnless(
    os.environ.get("FOUNDRY_TEST_SQUID")
    or os.environ.get("FOUNDRY_TEST_BACKEND") == "docker",
    "Set FOUNDRY_TEST_SQUID for isolated real native Squid tests.",
)
class NativeProtocolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.counters = {}
        cls.etag = '"v1"'
        cls.revoked = False
        cls.lock = threading.Lock()
        cls.body_size = 262144
        cls.backend = os.environ.get("FOUNDRY_TEST_BACKEND", "native")
        cls.upstream_host = (
            "host.docker.internal" if cls.backend == "docker" else "127.0.0.1"
        )
        cls.upstream = ThreadingHTTPServer(
            ("0.0.0.0" if cls.backend == "docker" else "127.0.0.1", 0), Upstream
        )
        cls.thread = threading.Thread(target=cls.upstream.serve_forever, daemon=True)
        cls.thread.start()
        cls.temp = tempfile.TemporaryDirectory(prefix="native integration ")
        cls.store = Store(cls.temp.name)
        cls.c = dict(
            DEFAULT,
            backend=cls.backend,
            proxy_port=free_port(),
            pac_port=free_port(),
            squid_bin=os.environ.get("FOUNDRY_TEST_SQUID", ""),
            quota_mib=1024,
            max_object_mib=512,
            servers=[f"http://{cls.upstream_host}:{cls.upstream.server_port}"],
        )
        cls.store.save(cls.c)
        cls.cli("install", "--backend", cls.backend)
        cls.cli("start")

    @classmethod
    def tearDownClass(cls):
        cls.cli("stop")
        if cls.backend == "docker":
            from foundrycache.backends import Backend
            from foundrycache.runtime import owner

            Backend(cls.store, cls.store.load(), owner(cls.store)).compose("down", "-v")
        cls.upstream.shutdown()
        cls.upstream.server_close()
        cls.thread.join()
        cls.temp.cleanup()

    @classmethod
    def cli(cls, *args):
        script = Path(__file__).resolve().parents[2] / "foundry_cache.py"
        result = subprocess.run(
            [sys.executable, str(script), "--home", str(cls.store.root), *args],
            capture_output=True,
            text=True,
            timeout=90,
        )
        if result.returncode:
            raise AssertionError(result.stdout + result.stderr)
        return result.stdout

    @classmethod
    def fetch(cls, path, headers=None, upstream_port=None):
        port = upstream_port or cls.upstream.server_port
        connection = http.client.HTTPConnection(
            "127.0.0.1", cls.c["proxy_port"], timeout=30
        )
        url = f"http://{cls.upstream_host}:{port}{path}"
        try:
            connection.request("GET", url, headers=headers or {})
            response = connection.getresponse()
            total = 0
            for chunk in iter(lambda: response.read(65536), b""):
                total += len(chunk)
            return response.status, total
        finally:
            connection.close()

    def test_etag_revalidation_has_no_second_full_upstream_transfer(self):
        path = "/assets/etag.png"
        self.assertEqual(self.fetch(path), (200, self.body_size))
        self.assertEqual(self.fetch(path), (200, self.body_size))
        self.assertEqual(self.counters[path]["bytes"], self.body_size)
        self.assertGreaterEqual(self.counters[path].get("304", 0), 1)

    def test_encoded_asset_names_are_forwarded_and_revalidated(self):
        for name in (
            "Ancient%20Ruins.png",
            "%D0%9A%D0%B0%D1%80%D1%82%D0%B0.png",
            "Map(1).png",
        ):
            path = "/assets/maps/" + name
            with self.subTest(path=path):
                self.assertEqual(self.fetch(path), (200, self.body_size))
                self.assertEqual(self.fetch(path), (200, self.body_size))
                self.assertEqual(self.counters[path]["bytes"], self.body_size)

    def test_encoded_backslash_traversal_remains_denied(self):
        self.assertEqual(self.fetch("/assets/%5c..%5cprivate")[0], 403)
        self.assertEqual(self.fetch("/assets/%252e%252e/private")[0], 403)
        for encoded in ("%00", "%01", "%09", "%0a", "%0d", "%7f"):
            with self.subTest(encoded=encoded):
                self.assertEqual(self.fetch("/assets/map" + encoded + ".png")[0], 403)

    def test_last_modified_revalidation(self):
        path = "/assets/modified.png"
        self.fetch(path)
        self.fetch(path)
        self.assertEqual(self.counters[path]["bytes"], self.body_size)
        self.assertGreaterEqual(self.counters[path].get("304", 0), 1)

    def test_changed_resource_is_replaced(self):
        path = "/assets/changed.png"
        self.fetch(path)
        old = type(self).etag
        type(self).etag = '"v2"'
        try:
            self.fetch(path)
            self.assertEqual(self.counters[path]["bytes"], 2 * self.body_size)
        finally:
            type(self).etag = old

    def test_no_store_never_reuses_body(self):
        path = "/assets/no-store.png"
        self.fetch(path)
        self.fetch(path)
        self.assertEqual(self.counters[path]["bytes"], 2 * self.body_size)
        self.assertEqual(self.counters[path].get("304", 0), 0)

    def test_authentication_is_not_shared(self):
        path = "/assets/auth.png"
        self.fetch(path, {"Authorization": "Bearer synthetic-a"})
        self.fetch(path, {"Authorization": "Bearer synthetic-b"})
        self.assertEqual(self.counters[path]["bytes"], 2 * self.body_size)

    def test_cookie_responses_revalidate_with_current_session(self):
        path = "/assets/cookie.png"
        self.fetch(path, {"Cookie": "session=synthetic-a"})
        self.fetch(path, {"Cookie": "session=synthetic-a"})
        self.assertEqual(self.counters[path]["bytes"], self.body_size)
        self.fetch(path, {"Cookie": "session=synthetic-b"})
        self.assertEqual(self.counters[path]["bytes"], 2 * self.body_size)
        type(self).revoked = True
        try:
            self.assertEqual(
                self.fetch(path, {"Cookie": "session=synthetic-b"})[0], 403
            )
        finally:
            type(self).revoked = False

    def test_cookie_cache_requires_public_or_unqualified_no_cache(self):
        for name in ("fresh", "qualified", "no-store", "private"):
            path = f"/assets/cookie-{name}.png"
            with self.subTest(name=name):
                headers = {"Cookie": "session=synthetic-a"}
                self.fetch(path, headers)
                self.fetch(path, headers)
                self.assertEqual(self.counters[path]["bytes"], 2 * self.body_size)

    def test_cookie_public_response_can_be_reused(self):
        path = "/assets/cookie-public.png"
        self.fetch(path, {"Cookie": "session=synthetic-a"})
        self.fetch(path, {"Cookie": "session=synthetic-b"})
        self.assertEqual(self.counters[path]["bytes"], self.body_size)

    def test_cookie_cannot_reuse_unmarked_anonymous_fresh_response(self):
        path = "/assets/anonymous-fresh.png"
        self.fetch(path)
        self.fetch(path, {"Cookie": "session=synthetic-a"})
        self.assertEqual(self.counters[path]["bytes"], 2 * self.body_size)

    def test_private_response_is_not_stored(self):
        path = "/assets/private.png"
        self.fetch(path)
        self.fetch(path)
        self.assertEqual(self.counters[path]["bytes"], 2 * self.body_size)

    def test_revoked_resource_is_not_served_from_cache(self):
        path = "/assets/revoke.png"
        self.fetch(path)
        type(self).revoked = True
        try:
            self.assertEqual(self.fetch(path)[0], 403)
        finally:
            type(self).revoked = False

    def test_unregistered_port_and_application_paths_are_denied(self):
        self.assertEqual(self.fetch("/api/state")[0], 403)
        self.assertEqual(
            self.fetch("/assets/map.png", upstream_port=free_port())[0], 403
        )
        self.assertEqual(self.fetch("/assets/../private")[0], 403)
        self.assertEqual(self.fetch("/assets/%2e%2e/private")[0], 403)

    def test_restart_preserves_cached_asset(self):
        path = "/assets/restart.png"
        self.fetch(path)
        self.cli("stop")
        self.cli("start")
        self.fetch(path)
        self.assertEqual(self.counters[path]["bytes"], self.body_size)

    def test_concurrent_requests_stream_complete_responses(self):
        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(
                pool.map(lambda _: self.fetch("/assets/concurrent.png"), range(6))
            )
        self.assertTrue(all(r == (200, self.body_size) for r in results))

    def test_vary_keeps_representations_separate(self):
        path = "/assets/vary.png"
        self.fetch(path, {"X-Variant": "a"})
        self.fetch(path, {"X-Variant": "b"})
        self.fetch(path, {"X-Variant": "a"})
        self.assertEqual(self.counters[path]["bytes"], 2 * self.body_size)

    def test_partial_response_is_not_mistaken_for_full_asset(self):
        path = "/assets/range.png"
        self.assertEqual(self.fetch(path, {"Range": "bytes=0-1023"}), (206, 1024))
        self.assertEqual(self.fetch(path), (200, self.body_size))
        self.assertEqual(self.fetch(path), (200, self.body_size))
        self.assertEqual(self.counters[path]["bytes"], self.body_size + 1024)

    def test_cached_range_is_served_correctly(self):
        path = "/assets/cached-range.png"
        self.fetch(path)
        self.assertEqual(self.fetch(path, {"Range": "bytes=0-1023"}), (206, 1024))

    def test_redirect_is_not_followed_by_measurement(self):
        from foundrycache.diagnostics import test_asset

        url = f"http://{self.upstream_host}:{self.upstream.server_port}/assets/redirect.png"
        with self.assertRaises(ValueError):
            test_asset(self.c, url)

    def test_interrupted_body_is_not_reused_as_complete(self):
        path = "/assets/interrupt.png"
        try:
            first = self.fetch(path)
            self.assertLess(first[1], self.body_size)
        except http.client.IncompleteRead:
            pass
        self.assertEqual(self.fetch(path), (200, self.body_size))
        self.assertEqual(self.counters[path]["bytes"], self.body_size + 1024)

    def test_real_chromium_uses_pac(self):
        selected = os.environ.get("FOUNDRY_TEST_BROWSER")
        if not selected:
            self.skipTest(
                "Set FOUNDRY_TEST_BROWSER for isolated headless PAC acceptance."
            )
        from foundrycache.browser import executable

        binary = executable(selected)
        if not binary:
            self.skipTest("Selected browser is not installed.")
        result = subprocess.run(
            [
                binary,
                "--headless=new",
                "--disable-gpu",
                "--no-first-run",
                "--disable-background-networking",
                "--disable-sync",
                "--disable-extensions",
                "--user-data-dir=" + str(self.store.root / "headless-profile"),
                f"--proxy-pac-url=http://127.0.0.1:{self.c['pac_port']}/proxy.pac",
                "--proxy-bypass-list=<-loopback>",
                "--virtual-time-budget=10000",
                "--dump-dom",
                f"http://127.0.0.1:{self.upstream.server_port}/browser",
            ],
            capture_output=True,
            text=True,
            timeout=45,
        )
        self.assertEqual(result.returncode, 0, result.stderr[-1000:])
        self.assertIn("PAC_OK", result.stdout)
        self.assertEqual(self.counters["/assets/browser.png"]["bytes"], self.body_size)
        self.assertGreaterEqual(self.counters["/assets/browser.png"].get("304", 0), 1)

    def test_large_file_streaming(self):
        if not os.environ.get("FOUNDRY_TEST_LARGE"):
            self.skipTest("Set FOUNDRY_TEST_LARGE for the 316294591-byte test.")
        path = "/assets/large.png"
        started = time.monotonic()
        result = self.fetch(path)
        first = time.monotonic() - started
        started = time.monotonic()
        again = self.fetch(path)
        second = time.monotonic() - started
        self.assertEqual(result, (200, 316294591))
        self.assertEqual(again, result)
        self.assertEqual(self.counters[path]["bytes"], 316294591)
        print(
            f"LARGE_FILE bytes=316294591 first={first:.6f}s revalidated={second:.6f}s upstream_body_bytes={self.counters[path]['bytes']}",
            flush=True,
        )


class Upstream(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def do_GET(self):
        cls = NativeProtocolTests
        path = self.path
        if path in ("/assets/revoke.png", "/assets/cookie.png") and cls.revoked:
            self.send_response(403)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if path == "/browser":
            html = b"""<!doctype html><body>pending<script>
            async function run() {
              await fetch('/assets/browser.png');
              await fetch('/assets/browser.png');
              document.body.textContent = 'PAC_OK';
            }
            run().catch(e => document.body.textContent = 'PAC_FAILED');
            </script>"""
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)
            return
        if path == "/assets/redirect.png":
            self.send_response(302)
            self.send_header("Location", "/api/private-state")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        no_store = path.endswith("no-store.png")
        private = path.endswith("private.png")
        last_modified = path.endswith("modified.png")
        tag = (
            '"variant-' + self.headers.get("X-Variant", "a") + '"'
            if path.endswith("vary.png")
            else cls.etag
        )
        if path == "/assets/cookie.png":
            tag = '"' + self.headers.get("Cookie", "anonymous") + '"'
        unchanged = (
            not no_store
            and not private
            and (
                (
                    last_modified
                    and self.headers.get("If-Modified-Since")
                    == "Wed, 21 Oct 2015 07:28:00 GMT"
                )
                or (not last_modified and self.headers.get("If-None-Match") == tag)
            )
        )
        size = 316294591 if path.endswith("large.png") else cls.body_size
        ranged = self.headers.get("Range") == "bytes=0-1023" and not unchanged
        transfer = 1024 if ranged else size
        with cls.lock:
            counter = cls.counters.setdefault(path, {"bytes": 0})
            interrupted = (
                path.endswith("interrupt.png") and counter.get("attempts", 0) == 0
            )
            counter["attempts"] = counter.get("attempts", 0) + 1
            if interrupted:
                transfer = 1024

            if unchanged:
                counter["304"] = counter.get("304", 0) + 1
            else:
                counter["bytes"] += transfer
        self.send_response(304 if unchanged else 206 if ranged else 200)
        cache_control = (
            "no-store" if no_store else "private, no-cache" if private else "no-cache"
        )
        if path.endswith("fresh.png"):
            cache_control = "max-age=600"
        elif path.endswith("public.png"):
            cache_control = "public, max-age=600"
        elif path.endswith("qualified.png"):
            cache_control = 'no-cache="Set-Cookie", max-age=600'
        self.send_header("Cache-Control", cache_control)
        if path.endswith("vary.png"):
            self.send_header("Vary", "X-Variant")
        if last_modified:
            self.send_header("Last-Modified", "Wed, 21 Oct 2015 07:28:00 GMT")
        else:
            self.send_header("ETag", tag)
        if not unchanged:
            self.send_header("Content-Length", str(1024 if ranged else size))
            self.send_header("Accept-Ranges", "bytes")
            if ranged:
                self.send_header("Content-Range", f"bytes 0-1023/{size}")
            self.send_header("Content-Type", "image/png")
        self.end_headers()
        if not unchanged:
            block = b"x" * 65536
            remaining = transfer
            started = time.monotonic()
            transferred = 0
            while remaining:
                count = min(remaining, len(block))
                self.wfile.write(block[:count])
                remaining -= count
                transferred += count
                if path.endswith("large.png") and os.environ.get("FOUNDRY_TEST_MBPS"):
                    target = transferred / (
                        float(os.environ["FOUNDRY_TEST_MBPS"]) * 1000000 / 8
                    )
                    time.sleep(max(0, target - (time.monotonic() - started)))
            if interrupted:
                self.close_connection = True


def free_port():
    import socket

    with socket.socket() as connection:
        connection.bind(("127.0.0.1", 0))
        return connection.getsockname()[1]
