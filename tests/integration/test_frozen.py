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
                setup_home = Path(folder) / "menu first setup"
                binary = json.loads(cli("config"))["squid_bin"]
                prepare = subprocess.run(
                    [
                        executable,
                        "--home",
                        str(setup_home),
                        "config",
                        "--squid-bin",
                        binary,
                        "--proxy-port",
                        str(free_port()),
                        "--pac-port",
                        str(free_port()),
                    ],
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                self.assertEqual(prepare.returncode, 0, prepare.stdout + prepare.stderr)
                setup = subprocess.run(
                    [executable, "--home", str(setup_home), "menu"],
                    input=f"1\nn\ny\nhttp://127.0.0.1:{server.server_port}\nSynthetic menu\ny\n0\n0\n",
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=60,
                )
                self.assertEqual(setup.returncode, 0, setup.stdout + setup.stderr)
                self.assertNotIn("Error:", setup.stdout)
                self.assertTrue((setup_home / "installed.json").is_file())
                saved = json.loads((setup_home / "current.json").read_text())
                self.assertEqual(
                    saved["config"]["servers"][0]["name"], "Synthetic menu"
                )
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
                menu = subprocess.run(
                    [executable, "--home", folder, "menu"],
                    input="5\n6\n0\n",
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                self.assertEqual(menu.returncode, 0, menu.stdout + menu.stderr)
                self.assertIn("Cache statistics", menu.stdout)
                self.assertIn('"proxy_ready": true', menu.stdout)
                self.assertNotIn("Error:", menu.stdout)
                wrapper = Path(executable).with_name("Foundry Cache.cmd")
                self.assertTrue(
                    wrapper.is_file(), "Build the complete Windows package first."
                )
                wrapped = subprocess.run(
                    [os.environ.get("COMSPEC", "cmd.exe"), "/d", "/c", str(wrapper)],
                    input="0\n",
                    env={**env, "FOUNDRY_CACHE_HOME": folder},
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                self.assertEqual(wrapped.returncode, 0, wrapped.stdout + wrapped.stderr)
                self.assertIn("Foundry Cache - quick menu", wrapped.stdout)
                manual = subprocess.run(
                    [executable, "--home", folder, "menu"],
                    input="3\n5\n0\n",
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                self.assertEqual(manual.returncode, 0, manual.stdout + manual.stderr)
                self.assertNotIn("Error:", manual.stdout)
                cli("stop")
                quick_wrapper = Path(executable).with_name("Start Campaign.cmd")
                self.assertTrue(quick_wrapper.is_file())
                quick = subprocess.run(
                    [
                        os.environ.get("COMSPEC", "cmd.exe"),
                        "/d",
                        "/c",
                        str(quick_wrapper),
                    ],
                    input="",
                    env={**env, "FOUNDRY_CACHE_HOME": folder},
                    capture_output=True,
                    text=True,
                    timeout=45,
                )
                self.assertEqual(quick.returncode, 0, quick.stdout + quick.stderr)
                self.assertIn("Cache-only mode", quick.stdout)
                self.assertNotIn("Choose a number", quick.stdout)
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
