"""Validated configuration shared by PAC and Squid generation."""

import copy
import ipaddress
import re
from urllib.parse import urlsplit

DEFAULT = {
    "servers": [],
    "backend": "native",
    "quota_mib": 20480,
    "max_object_mib": 2048,
    "proxy_port": 3128,
    "pac_port": 8089,
    "squid_bin": "",
    "cache_dir": "",
}
HOST = re.compile(r"(?=.{1,253}$)[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?$")
PATH = re.compile(r"/[A-Za-z0-9_./~-]+/")


def origin(value):
    """Normalize a credential-free HTTP origin; HTTPS caching is unsupported."""
    if not isinstance(value, str) or any(ord(c) < 33 or ord(c) == 127 for c in value):
        raise ValueError(
            "Provide an HTTP origin without whitespace or control characters."
        )
    u = urlsplit(value)
    if (
        u.scheme != "http"
        or not u.hostname
        or u.username is not None
        or u.password is not None
        or u.path not in ("", "/")
        or u.query
        or u.fragment
        or "\\" in value
        or "%" in u.netloc
        or u.netloc.endswith(":")
    ):
        raise ValueError(
            "Provide an HTTP origin without credentials, path, query or fragment."
        )
    host = u.hostname.encode("idna").decode("ascii").lower().rstrip(".")
    try:
        address = ipaddress.ip_address(host)
        if address.version != 4:
            raise ValueError("IPv6 upstream origins are not supported yet.")
        host = str(address)
    except ValueError:
        if not HOST.fullmatch(host) or any(
            not label or len(label) > 63 or label.startswith("-") or label.endswith("-")
            for label in host.split(".")
        ):
            raise ValueError("Invalid upstream hostname.") from None
        if re.fullmatch(r"[0-9.]+", host):
            raise ValueError("Invalid IPv4 address.")
    port = u.port if u.port is not None else 80
    if not 1 <= port <= 65535:
        raise ValueError("Port must be between 1 and 65535.")
    return f"http://{host}:{port}"


def prefix(value):
    """Validate a static-resource path prefix without wildcard interpretation."""
    if (
        not isinstance(value, str)
        or not PATH.fullmatch(value)
        or any(part in (".", "..") for part in value.split("/"))
    ):
        raise ValueError(
            "Resource prefixes must be explicit paths such as /assets/; no traversal or wildcards."
        )
    return value


def validate(value):
    """Return an independent normalized configuration or reject it."""
    if not isinstance(value, dict):
        raise ValueError("Configuration must be an object.")
    unknown = set(value) - set(DEFAULT)
    if unknown:
        raise ValueError("Unknown configuration keys: " + ", ".join(sorted(unknown)))
    c = copy.deepcopy(DEFAULT)
    c.update(copy.deepcopy(value))
    for key in ("quota_mib", "max_object_mib", "proxy_port", "pac_port"):
        if type(c[key]) is not int:
            raise ValueError(f"{key} must be an integer.")
    if not 128 <= c["max_object_mib"] <= c["quota_mib"] <= 1048576:
        raise ValueError("Require 128 <= maximum object MiB <= quota MiB <= 1048576.")
    if any(not 1024 <= c[k] <= 65535 for k in ("proxy_port", "pac_port")):
        raise ValueError("Local ports must be between 1024 and 65535.")
    if c["proxy_port"] == c["pac_port"]:
        raise ValueError("Proxy and PAC ports must differ.")
    if c["backend"] not in ("native", "docker"):
        raise ValueError("Backend must be native or docker.")
    if not isinstance(c["squid_bin"], str) or any(x in c["squid_bin"] for x in '\n\r"'):
        raise ValueError("Invalid Squid executable path.")
    if not isinstance(c["cache_dir"], str) or any(x in c["cache_dir"] for x in '\n\r"'):
        raise ValueError("Invalid cache directory.")
    if c["cache_dir"]:
        from pathlib import Path

        candidate = Path(c["cache_dir"])
        if any(part == ".." for part in candidate.parts):
            raise ValueError("Cache directory cannot contain traversal components.")
        if any(
            p.is_symlink() or (hasattr(p, "is_junction") and p.is_junction())
            for p in (candidate, *candidate.parents)
        ):
            raise ValueError("Cache directories cannot traverse links or junctions.")
        if not candidate.is_absolute():
            raise ValueError("Cache directories must be absolute.")
        if c["backend"] != "native":
            raise ValueError(
                "Custom cache directories are supported by the native backend only."
            )
    if not isinstance(c["servers"], list):
        raise ValueError("servers must be a list.")
    servers = {}
    for item in c["servers"]:
        if isinstance(item, str):
            item = {"origin": item, "name": "", "paths": ["/assets/"]}
        if (
            not isinstance(item, dict)
            or set(item) - {"origin", "name", "paths"}
            or "origin" not in item
        ):
            raise ValueError("Invalid server entry.")
        url = origin(item["origin"])
        name = item.get("name", "")
        paths = item.get("paths", ["/assets/"])
        if (
            not isinstance(name, str)
            or len(name) > 120
            or any(ord(x) < 32 for x in name)
        ):
            raise ValueError(
                "Server names must contain at most 120 printable characters."
            )
        if not isinstance(paths, list) or not paths:
            raise ValueError("A server needs at least one resource prefix.")
        paths = sorted(set(prefix(p) for p in paths))
        if url in servers:
            raise ValueError("Duplicate server origin.")
        servers[url] = {"origin": url, "name": name, "paths": paths}
    c["servers"] = [servers[k] for k in sorted(servers)]
    return c


def allowed_url(c, url):
    """Check that a test URL belongs to an explicit server and safe asset prefix."""
    if not isinstance(url, str) or any(ord(x) < 33 or ord(x) == 127 for x in url):
        return False
    try:
        u = urlsplit(url)
        base = origin(f"{u.scheme}://{u.netloc}")
        if (
            u.fragment
            or "\\" in url
            or re.search(r"%2e|%2f|%5c|%25|%0[0-9a-f]|%1[0-9a-f]|%7f", u.path, re.I)
        ):
            return False
        if any(segment in (".", "..") for segment in u.path.split("/")):
            return False
        return any(
            s["origin"] == base and any(u.path.startswith(p) for p in s["paths"])
            for s in validate(c)["servers"]
        )
    except (ValueError, UnicodeError):
        return False
