"""Generate consistent, restrictive Squid and PAC configuration."""

import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

from .config import validate

SQUID_IMAGE = "ubuntu/squid@sha256:6a097f68bae708cedbabd6188d68c7e2e7a38cedd05a176e1cc0ba29e3bbe029"


def squid_path(path):
    """Use forward-slash absolute paths accepted by the tested Cygwin Windows build."""
    value = Path(path).resolve().as_posix()
    if any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError("Squid paths cannot contain control characters.")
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

    def quote(value):
        return json.dumps(value, ensure_ascii=False)

    lines = [
        "configuration_includes_quoted_values off",
        f"http_port {bind}{c['proxy_port']}",
        "acl methods method GET HEAD",
        "acl plain proto HTTP",
        r"acl traversal urlpath_regex -i %2e %2f %5c %25 %00 %0a %0d /[.][.]?([/?]|$) [\\]",
        "acl safe_path urlpath_regex ^/[^\x01-\x1f\x7f]*$",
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
        'acl simple_cache_control rep_header Cache-Control ^[^"]*$',
        "acl public_response rep_header Cache-Control -i (^|,)[[:space:]]*public[[:space:]]*(,|$)",
        "acl revalidated_response rep_header Cache-Control -i (^|,)[[:space:]]*no-cache[[:space:]]*(,|$)",
        "store_miss deny session !simple_cache_control",
        "store_miss deny session !public_response !revalidated_response",
        "store_miss allow all",
        "send_hit deny session !simple_cache_control",
        "send_hit deny session !public_response !revalidated_response",
        "send_hit allow all",
        "cache_mem 128 MB",
        "maximum_object_size_in_memory 512 KB",
        f"maximum_object_size {c['max_object_mib']} MB",
        "cache_swap_low 90",
        "cache_swap_high 95",
        "cache_replacement_policy lru",
        "refresh_pattern . 0 0% 0",
        "logformat foundry %ts.%03tu %Ss/%03>Hs %<st %rm",
        "configuration_includes_quoted_values on",
        f"cache_dir ufs {quote(data)} {c['quota_mib']} 16 256",
        f"access_log {quote('stdio:' + logs + '/access.log')} foundry",
        f"cache_log {quote(logs + '/cache.log')}",
        f"pid_filename {quote(pid)}",
        "visible_hostname foundry-cache",
        "shutdown_lifetime 2 seconds",
        "configuration_includes_quoted_values off",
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
  if (!match || /%2e|%2f|%5c|%25|%0[0-9a-f]|%1[0-9a-f]|%7f|\\\\/i.test(match[2] || "/")) return "DIRECT";
  var authority = match[1].toLowerCase();
  var path = (match[2] || "/").split("?")[0];
  if (/[\\x00-\\x20\\x7f]/.test(path)) return "DIRECT";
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
    source = Path(generation).resolve().as_posix().replace("$", "$$")
    host_gateway = (
        '    extra_hosts:\n      - "host.docker.internal:host-gateway"\n'
        if sys.platform == "linux"
        else ""
    )
    return f"""services:
  squid:
    image: {SQUID_IMAGE}
    restart: unless-stopped
    ports:
      - "127.0.0.1:{c["proxy_port"]}:{c["proxy_port"]}"
{host_gateway}    volumes:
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
