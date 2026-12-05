"""Privacy-conscious statistics and explicit HTTP asset measurements."""

import http.client
import re
import shutil
import socket
import time
from urllib.parse import urlsplit

from .backends import check_ports, native_binary, port_open, run
from .config import allowed_url
from .runtime import health


def statistics(text):
    values = {
        "requests": 0,
        "cache_hits": 0,
        "misses": 0,
        "revalidations": 0,
        "bytes_delivered": 0,
        "bytes_delivered_on_hits": 0,
    }
    for line in text.splitlines() if isinstance(text, str) else text:
        parts = line.split()
        if len(parts) != 4 or not re.fullmatch(r"[A-Z_]+/[0-9]{3}", parts[1]):
            continue
        try:
            size = int(parts[2])
        except ValueError:
            continue
        if size < 0:
            continue
        if parts[3] not in ("GET", "HEAD") or parts[1].endswith("/000"):
            continue
        result = parts[1].split("/")[0]
        values["requests"] += 1
        values["bytes_delivered"] += size
        if result == "TCP_REFRESH_UNMODIFIED":
            values["revalidations"] += 1
        if result in (
            "TCP_HIT",
            "TCP_MEM_HIT",
            "TCP_OFFLINE_HIT",
            "TCP_REFRESH_UNMODIFIED",
            "TCP_IMS_HIT",
            "TCP_NEGATIVE_HIT",
        ):
            values["cache_hits"] += 1
            values["bytes_delivered_on_hits"] += size
        elif result in ("TCP_MISS", "TCP_REFRESH_MODIFIED", "TCP_CLIENT_REFRESH_MISS"):
            values["misses"] += 1
    values["hit_ratio"] = (
        values["cache_hits"] / values["requests"] if values["requests"] else 0
    )
    values["upstream_bytes"] = None
    values["estimated_traffic_saved"] = None
    values["note"] = (
        "Delivered bytes include response headers. Revalidation transfers upstream headers; exact upstream traffic and savings are not measured."
    )
    return values


def test_asset(c, url, limit=None):
    if not allowed_url(c, url):
        raise ValueError(
            "Use a registered HTTP asset URL; traversal and redirects are not allowed."
        )
    results = []
    for attempt in range(2):
        connection = http.client.HTTPConnection(
            "127.0.0.1", c["proxy_port"], timeout=30
        )
        headers = {"Host": urlsplit(url).netloc}
        if limit:
            headers["Range"] = f"bytes=0-{limit - 1}"
        started = time.monotonic()
        total = 0
        try:
            connection.request("GET", url, headers=headers)
            response = connection.getresponse()
            if response.status not in (200, 206):
                raise ValueError(
                    f"Asset request returned HTTP {response.status}; redirects are not followed."
                )
            for block in iter(lambda: response.read(65536), b""):
                total += len(block)
            length = response.getheader("Content-Length")
            if length is not None and total != int(length):
                raise ValueError("Asset transfer was incomplete.")
            results.append(
                {
                    "attempt": attempt + 1,
                    "status": response.status,
                    "bytes_delivered": total,
                    "seconds": round(time.monotonic() - started, 6),
                    "cache_status": response.getheader("Cache-Status"),
                    "partial": response.status == 206,
                }
            )
        finally:
            connection.close()
    return results


def doctor(store, check_upstream=False):
    c = store.load()
    checks = []

    def check(name, callback):
        try:
            result = callback()
            if result is False:
                raise ValueError("check failed")
            checks.append({"check": name, "ok": True})
        except (ValueError, OSError, socket.gaierror):
            checks.append({"check": name, "ok": False})

    def writable():
        import tempfile

        target = store.root
        while not target.exists():
            target = target.parent
        with tempfile.TemporaryFile(dir=target) as stream:
            stream.write(b"probe")
            stream.flush()
        return True

    check("configuration", lambda: store.load())
    check("state_directory_permissions", writable)
    if c["backend"] == "native":
        check("squid_binary", lambda: run([native_binary(c), "-v"]))
    else:
        check(
            "docker_engine",
            lambda: run(["docker", "info", "--format", "{{.ServerVersion}}"]),
        )
        check("docker_compose", lambda: run(["docker", "compose", "version"]))
    state = health(store)
    check("ports_available_or_owned", lambda: True if state else check_ports(c))
    check("owned_pac_server", lambda: state is not None)
    check("proxy_listener", lambda: port_open(c["proxy_port"]))
    check(
        "free_disk_reserve",
        lambda: shutil.disk_usage(
            store.root if store.root.exists() else store.root.parent
        ).free
        >= 512 * 1024 * 1024,
    )
    if check_upstream:
        for index, server in enumerate(c["servers"]):
            u = urlsplit(server["origin"])

            def reachable(u=u):
                with socket.create_connection((u.hostname, u.port), timeout=3):
                    return True

            check(f"server_{index + 1}_tcp_connectivity", reachable)
    return {
        "backend": c["backend"],
        "checks": checks,
        "notes": [
            "Browser extensions and effective OS/browser PAC use require a browser verification.",
            "A failed upstream TCP check can indicate VPN/routing, DNS, or server availability.",
            "HTTPS caching and TLS interception are unsupported.",
        ],
    }
