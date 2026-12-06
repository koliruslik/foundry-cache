"""Opt-in frozen Windows executable acceptance without Python or Docker on PATH."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
import unittest


@unittest.skipUnless(
    os.environ.get("FOUNDRY_TEST_EXE") and os.environ.get("FOUNDRY_TEST_MSI"),
    "Set FOUNDRY_TEST_EXE and FOUNDRY_TEST_MSI for frozen acceptance.",
)
class FrozenAcceptance(unittest.TestCase):
    def test_install_use_restart_and_uninstall_without_python_on_path(self):
        executable = str(Path(os.environ["FOUNDRY_TEST_EXE"]).resolve())
        installer = str(Path(os.environ["FOUNDRY_TEST_MSI"]).resolve())
        with tempfile.TemporaryDirectory(prefix="frozen cache ") as folder:
            server = ThreadingHTTPServer(("127.0.0.1", 0), Asset)
            server.body_bytes = 0
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            env = os.environ.copy()
            env["PATH"] = str(
                Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32"
            )
            env.pop("PYTHONHOME", None)
            env.pop("PYTHONPATH", None)

            def cli(*args):
                result = subprocess.run(
                    [executable, "--home", folder, *args],
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=120,
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                return result.stdout

            try:
                cli(
                    "config",
                    "--proxy-port",
                    str(free_port()),
                    "--pac-port",
                    str(free_port()),
                    "--quota-mib",
                    "256",
                    "--max-object-mib",
                    "128",
                )
                if os.environ.get("FOUNDRY_TEST_DOWNLOAD"):
                    cli("install", "--backend", "native")
                else:
                    cli("install", "--backend", "native", "--msi", installer)
                cli(
                    "add",
                    f"http://127.0.0.1:{server.server_port}",
                    "--name",
                    "Synthetic",
                )
                cli("start")
                url = f"http://127.0.0.1:{server.server_port}/assets/synthetic.png"
                results = json.loads(cli("test", url))
                self.assertTrue(all(x["bytes_delivered"] == 32768 for x in results))
                self.assertEqual(server.body_bytes, 32768)
                self.assertTrue(json.loads(cli("status"))["runtime"]["proxy_ready"])
                follower = subprocess.Popen(
                    [executable, "--home", folder, "logs", "--follow"],
                    env=env,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                try:
                    import time

                    time.sleep(0.3)
                    self.assertIsNone(follower.poll())
                    cli("stop")
                finally:
                    if os.name == "nt":
                        subprocess.run(
                            ["taskkill.exe", "/PID", str(follower.pid), "/T", "/F"],
                            capture_output=True,
                            check=True,
                        )
                    else:
                        follower.terminate()
                    follower.wait(timeout=10)
                cli("start")
                cli("test", url)
                self.assertEqual(server.body_bytes, 32768)
                metrics = json.loads(cli("stats"))
                self.assertGreaterEqual(metrics["revalidations"], 3)
                cli("stop")
                cli("update")
                cli("clear", "--confirm")
                cli("start")
                cli("test", url)
                self.assertEqual(server.body_bytes, 65536)
                cli("stop")
                cli("uninstall", "--confirm")
                self.assertTrue((Path(folder) / "cache" / "swap.state").exists())
                self.assertFalse((Path(folder) / "installed.json").exists())
            finally:
                try:
                    cli("stop")
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join()


class Asset(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        unchanged = self.headers.get("If-None-Match") == '"frozen-v1"'
        self.send_response(304 if unchanged else 200)
        self.send_header("ETag", '"frozen-v1"')
        self.send_header("Cache-Control", "no-cache")
        if not unchanged:
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", "32768")
        self.end_headers()
        if not unchanged:
            self.wfile.write(b"x" * 32768)
            self.server.body_bytes += 32768


def free_port():
    with socket.socket() as connection:
        connection.bind(("127.0.0.1", 0))
        return connection.getsockname()[1]
