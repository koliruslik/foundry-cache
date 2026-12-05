"""Loopback PAC server and authenticated supervisor for one owned installation."""

import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid

from . import __version__
from .backends import Backend, claim_cache, check_ports, native_binary, port_open, run
from .storage import atomic


def owner(store, create=False):
    path = store.root / "owner.json"
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Invalid installation ownership record.")
        if (
            not isinstance(data.get("id"), str)
            or len(data["id"]) != 32
            or any(x not in "0123456789abcdef" for x in data["id"])
            or not isinstance(data.get("token"), str)
            or len(data["token"]) != 64
        ):
            raise ValueError("Invalid installation ownership record.")
        return data
    if not create:
        raise ValueError("Installation is not owned by this CLI. Run install first.")
    with store.lock():
        if path.exists():
            return owner(store)
        data = {"id": uuid.uuid4().hex, "token": secrets.token_hex(32)}
        atomic(path, json.dumps(data) + "\n")
        if os.name != "nt":
            path.chmod(0o600)
        return data


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(
            req.full_url, code, "Local control redirects are refused.", headers, fp
        )


def request(c, route="/health", token=None, challenge=None):
    headers = {"X-Foundry-Token": token} if token else {}
    if challenge:
        headers["X-Foundry-Challenge"] = challenge
    req = urllib.request.Request(
        f"http://127.0.0.1:{c['pac_port']}{route}",
        data=b"" if token else None,
        headers=headers,
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with opener.open(req, timeout=2) as response:
        payload = response.read(16385)
        if len(payload) > 16384:
            raise ValueError("Unexpectedly large local control response.")
        return json.loads(payload)


def health(store):
    try:
        identity = owner(store)
        challenge = secrets.token_hex(32)
        data = request(store.load(), challenge=challenge)
        if not isinstance(data, dict):
            return None
        expected = hmac.new(
            identity["token"].encode(), challenge.encode(), "sha256"
        ).hexdigest()
        if data.get("id") == identity["id"] and hmac.compare_digest(
            data.get("proof", ""), expected
        ):
            return data
    except (OSError, ValueError, TypeError, urllib.error.URLError):
        pass
    return None


def ensure_stopped(store):
    if health(store) or (
        (store.root / "installed.json").exists()
        and port_open(store.load()["proxy_port"])
    ):
        raise ValueError(
            "Stop this installation before changing its configuration, then start to apply it."
        )


def command(store, *args):
    if getattr(sys, "frozen", False):
        return [sys.executable, "--home", str(store.root), *args]
    script = Path(__file__).resolve().parent.parent / "foundry_cache.py"
    return [sys.executable, str(script), "--home", str(store.root), *args]


def launch(store):
    c = store.load()
    identity = owner(store)
    backend = Backend(store, c, identity)
    installed = store.root / "installed.json"
    if (
        not installed.exists()
        or json.loads(installed.read_text()) != backend.installation_state()
    ):
        raise ValueError("Run install for the configured backend first.")
    if health(store):
        print("Already running.")
        return
    check_ports(c, skip_proxy=c["backend"] == "docker" and backend.docker_running())
    if c["backend"] == "native":
        claim_cache(store, c, identity)
    backend.validate(c, store.generation())
    if c["backend"] == "docker":
        backend.start_docker()
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    log_path = store.root / "runtime.log"
    try:
        with log_path.open("ab") as log:
            process = subprocess.Popen(
                command(store, "_serve"),
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=log,
                creationflags=flags,
                start_new_session=os.name != "nt",
                env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"},
            )
        deadline = time.monotonic() + 25
        while time.monotonic() < deadline:
            if process.poll() is not None:
                break
            state = health(store)
            if state and state["proxy_ready"]:
                atomic(
                    store.root / "run.json",
                    json.dumps(
                        {
                            "id": identity["id"],
                            "launcher_pid": process.pid,
                            "server_pid": state["pid"],
                        }
                    )
                    + "\n",
                )
                print(f"Running. PAC: http://127.0.0.1:{c['pac_port']}/proxy.pac")
                return
            time.sleep(0.15)
        stop(store)
        raise ValueError(
            "Startup did not become healthy. Check runtime.log and doctor."
        )
    except BaseException:
        if c["backend"] == "docker":
            backend.stop_docker()
        raise


def wait_process(pid, timeout=20):
    if type(pid) is not int or pid <= 0:
        raise ValueError("Invalid supervisor process identity.")
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        api = ctypes.WinDLL("kernel32", use_last_error=True)
        api.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        api.OpenProcess.restype = wintypes.HANDLE
        api.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        api.WaitForSingleObject.restype = wintypes.DWORD
        api.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = api.OpenProcess(0x100000, False, pid)
        if not handle:
            if ctypes.get_last_error() == 87:
                return
            raise ValueError("Cannot confirm supervisor process termination.")
        try:
            if api.WaitForSingleObject(handle, int(timeout * 1000)) != 0:
                raise ValueError(
                    "Supervisor process is still exiting; retry stop before removing files."
                )
        finally:
            api.CloseHandle(handle)
    else:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                proc = Path(f"/proc/{pid}/stat")
                if proc.exists() and proc.read_text().rsplit(")", 1)[1].split()[0] in (
                    "Z",
                    "X",
                ):
                    return
                os.kill(pid, 0)
            except ProcessLookupError:
                return
            time.sleep(0.05)
        raise ValueError("Supervisor process is still exiting.")


def stop(store):
    c = store.load()
    identity = owner(store)
    state = health(store)
    if state:
        request(c, "/control/stop", identity["token"])
        deadline = time.monotonic() + 15
        while port_open(c["pac_port"]) and time.monotonic() < deadline:
            time.sleep(0.1)
        if port_open(c["pac_port"]):
            raise ValueError("Supervisor is still stopping; do not remove its data.")
        wait_process(state["pid"])
        record = store.root / "run.json"
        if record.exists():
            launch_record = json.loads(record.read_text())
            if (
                launch_record.get("id") == identity["id"]
                and launch_record.get("server_pid") == state["pid"]
            ):
                wait_process(launch_record["launcher_pid"])
                record.unlink()
    if state and c["backend"] == "native" and port_open(c["proxy_port"]):
        raise ValueError(
            "The owned proxy has not finished stopping; cache data was not removed."
        )
    if c["backend"] == "docker" and (store.root / "installed.json").exists():
        Backend(store, c, identity).stop_docker()
    elif not state and port_open(c["proxy_port"]):
        raise ValueError(
            "No authenticated supervisor owns the active listener. Nothing was stopped."
        )
    print("Stopped. Cached resources were preserved.")


class PacServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, store, ready=None):
        self.store = store
        self.config = store.load()
        self.identity = owner(store)
        self.stop_event = threading.Event()
        self.ready = ready or (lambda: port_open(self.config["proxy_port"]))
        super().__init__(("127.0.0.1", self.config["pac_port"]), PacHandler)


class PacHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def valid_host(self):
        return self.headers.get("Host") in {
            f"127.0.0.1:{self.server.server_port}",
            f"localhost:{self.server.server_port}",
        }

    def send_data(self, status, data, kind):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def do_GET(self):
        if not self.valid_host() or self.headers.get("Origin"):
            self.send_data(403, b"Forbidden", "text/plain")
        elif self.path == "/proxy.pac":
            path = self.server.store.generation() / "proxy.pac"
            self.send_data(200, path.read_bytes(), "application/x-ns-proxy-autoconfig")
        elif self.path == "/health":
            value = {
                "id": self.server.identity["id"],
                "version": __version__,
                "pid": os.getpid(),
                "proxy_ready": self.server.ready(),
                "proof": hmac.new(
                    self.server.identity["token"].encode(),
                    self.headers.get("X-Foundry-Challenge", "").encode(),
                    "sha256",
                ).hexdigest(),
            }
            self.send_data(200, json.dumps(value).encode(), "application/json")
        else:
            self.send_data(404, b"Not found", "text/plain")

    do_HEAD = do_GET

    def do_POST(self):
        token = self.headers.get("X-Foundry-Token", "")
        if (
            not self.valid_host()
            or self.headers.get("Origin")
            or not hmac.compare_digest(token, self.server.identity["token"])
        ):
            self.send_data(403, b"Forbidden", "text/plain")
        elif self.path == "/control/stop":
            self.server.stop_event.set()
            self.send_data(200, b'{"stopping":true}', "application/json")
        else:
            self.send_data(404, b"Not found", "text/plain")


def serve(store):
    c = store.load()
    child = None
    with PacServer(store) as server:
        server.timeout = 0.3
        try:
            if c["backend"] == "native":
                child = subprocess.Popen(
                    [
                        native_binary(c),
                        "-N",
                        "-f",
                        str(store.generation() / "squid.conf"),
                    ],
                    stdin=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                )
            while not server.stop_event.is_set():
                if child and child.poll() is not None:
                    raise ValueError("Owned Squid process exited.")
                server.handle_request()
        finally:
            if child and child.poll() is None:
                try:
                    run(
                        [
                            native_binary(c),
                            "-f",
                            store.generation() / "squid.conf",
                            "-k",
                            "shutdown",
                        ]
                    )
                    child.wait(timeout=10)
                except (ValueError, subprocess.TimeoutExpired):
                    child.terminate()
                    child.wait(timeout=10)
