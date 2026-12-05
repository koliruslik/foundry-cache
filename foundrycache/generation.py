"""Generate consistent, restrictive Squid and PAC configuration."""

import json
import re
from pathlib import Path
from urllib.parse import urlsplit

from .config import validate

SQUID_IMAGE = "ubuntu/squid@sha256:6a097f68bae708cedbabd6188d68c7e2e7a38cedd05a176e1cc0ba29e3bbe029"


def squid_path(path):
    """Use forward-slash absolute paths accepted by the tested Cygwin Windows build."""
    value = Path(path).resolve().as_posix()
    if any(c.isspace() or c == '"' for c in value):
        raise ValueError(
            "Squid storage paths must not contain spaces; choose an explicit --home without spaces."
        )
    return value


def render(c, root=None):
    """Render Squid rules and a fail-open PAC from the same normalized registry."""
    c = validate(c)
    root = Path(root or ".").resolve()
    native = c["backend"] == "native"
    data = (
        squid_path(c["cache_dir"] or root / "cache") if native else "/var/spool/squid"
    )
    logs = squid_path(root / "logs") if native else "/var/log/squid"
    pid = squid_path(root / "squid.pid") if native else "/tmp/foundry-squid.pid"
    bind = "127.0.0.1:" if native else ""
    lines = [
        f"http_port {bind}{c['proxy_port']}",
        "acl methods method GET HEAD",
        "acl plain proto HTTP",
        "acl traversal urlpath_regex -i %2e %2f %5c %25 %00 %0a %0d /[.][.]?([/?]|$)",
        "acl safe_path urlpath_regex ^/[A-Za-z0-9_./~%-]*([?].*)?$",
        "http_access deny traversal",
    ]
    for i, server in enumerate(c["servers"]):
        u = urlsplit(server["origin"])
        patterns = " ".join("^" + re.escape(p) for p in server["paths"])
        lines += [
            f"acl host{i} dstdomain -n {u.hostname}",
            f"acl port{i} port {u.port}",
            f"acl assets{i} urlpath_regex {patterns}",
            f"http_access allow plain host{i} port{i} assets{i} methods safe_path",
        ]
    lines += [
        "http_access deny all",
        "acl credentialed req_header Authorization .",
        "acl session req_header Cookie .",
        "cache deny credentialed",
        "cache deny session",
        "cache_mem 128 MB",
        "maximum_object_size_in_memory 512 KB",
        f"maximum_object_size {c['max_object_mib']} MB",
        f"cache_dir ufs {data} {c['quota_mib']} 16 256",
        "cache_swap_low 90",
        "cache_swap_high 95",
        "cache_replacement_policy lru",
        "refresh_pattern . 0 0% 0",
        "logformat foundry %ts.%03tu %Ss/%03>Hs %<st %rm",
        f"access_log stdio:{logs}/access.log foundry",
        f"cache_log {logs}/cache.log",
        f"pid_filename {pid}",
        "visible_hostname foundry-cache",
        "shutdown_lifetime 2 seconds",
    ]
    rules = [
        {
            "host": urlsplit(s["origin"]).hostname,
            "port": urlsplit(s["origin"]).port,
            "paths": s["paths"],
        }
        for s in c["servers"]
    ]
    pac = """function FindProxyForURL(url, host) {
  var servers = SERVERS;
  var match = /^http:\\/\\/([^/]+)(\\/.*)?$/.exec(url);
  if (!match || /%2e|%2f|%5c|%25|%00|%0a|%0d|\\\\/i.test(match[2] || "/")) return "DIRECT";
  var authority = match[1].toLowerCase();
  var path = (match[2] || "/").split("?")[0];
  if (!/^\\/[A-Za-z0-9_./~%-]*$/.test(path)) return "DIRECT";
  if (/(^|\\/)\\.\\.?(\\/|$)/.test(path)) return "DIRECT";
  for (var i = 0; i < servers.length; i++) {
    var s = servers[i];
    if (authority !== s.host + ":" + s.port &&
        !(s.port === 80 && authority === s.host)) continue;
    for (var j = 0; j < s.paths.length; j++) {
      if (path.indexOf(s.paths[j]) === 0) return "PROXY 127.0.0.1:PORT; DIRECT";
    }
  }
  return "DIRECT";
}
""".replace("SERVERS", json.dumps(rules)).replace("PORT", str(c["proxy_port"]))
    return "\n".join(lines) + "\n", pac


def compose_text(c, generation):
    """Render one isolated Compose project; PAC is served by the CLI itself."""
    c = validate(c)
    source = Path(generation).resolve().as_posix()
    return f"""services:
  squid:
    image: {SQUID_IMAGE}
    restart: unless-stopped
    ports:
      - "127.0.0.1:{c["proxy_port"]}:{c["proxy_port"]}"
    volumes:
      - type: bind
        source: {json.dumps(source + "/squid.conf")}
        target: /etc/squid/squid.conf
        read_only: true
      - cache:/var/spool/squid
      - logs:/var/log/squid
volumes:
  cache:
  logs:
"""
