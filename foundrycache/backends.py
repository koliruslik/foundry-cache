"""Owned backend operations; no global container or service management."""

import json
import os
from pathlib import Path
import shutil
import socket
import subprocess

from .storage import atomic


def run(args, timeout=60):
    try:
        return subprocess.run(
            [str(x) for x in args],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except FileNotFoundError:
        raise ValueError("A required executable is missing. Run doctor.") from None
    except subprocess.CalledProcessError:
        raise ValueError(
            "Backend command failed. Check generated configuration and backend logs."
        ) from None
    except subprocess.TimeoutExpired:
        raise ValueError("Backend operation timed out.") from None


def port_open(port):
    with socket.socket() as connection:
        connection.settimeout(0.3)
        return connection.connect_ex(("127.0.0.1", port)) == 0


def check_ports(c, skip_proxy=False):
    for key in ("pac_port",) if skip_proxy else ("proxy_port", "pac_port"):
        with socket.socket() as connection:
            if os.name == "nt":
                connection.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                connection.bind(("127.0.0.1", c[key]))
            except OSError:
                raise ValueError(
                    f"Port {c[key]} is occupied. Choose isolated ports; existing services were not changed."
                ) from None


def native_binary(c):
    if c["squid_bin"]:
        if not Path(c["squid_bin"]).is_file():
            raise ValueError(
                "The configured Squid binary is missing. Select a valid --squid-bin or reinstall the owned dependency."
            )
        return str(Path(c["squid_bin"]).resolve())
    candidates = [shutil.which("squid") or ""]
    if os.name == "nt":
        candidates += [
            str(Path(os.environ.get("SystemDrive", "C:")) / "Squid/bin/squid.exe")
        ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return str(Path(candidate).resolve())
    raise ValueError(
        "Squid is missing. Run install --backend native, or supply --squid-bin."
    )


def cache_path(store, c):
    return Path(c["cache_dir"]).absolute() if c["cache_dir"] else store.root / "cache"


def claim_cache(store, c, identity, for_clear=False):
    path = cache_path(store, c)
    if path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction()):
        raise ValueError("Cache directory cannot be a symbolic link or junction.")
    path.mkdir(parents=True, exist_ok=True)
    marker = path / ".foundry-cache-owner"
    binary = str(Path(c["squid_bin"]).resolve()) if c["squid_bin"] else ""
    expected = {"id": identity["id"], "binary": binary}
    if marker.exists():
        if marker.is_symlink():
            raise ValueError("Cache ownership marker cannot be a link.")
        try:
            saved = json.loads(marker.read_text())
        except ValueError:
            raise ValueError(
                "Cache ownership metadata is unsupported; preserve it and choose a new cache directory."
            ) from None
        if not isinstance(saved, dict) or saved.get("id") != identity["id"]:
            raise ValueError("Cache directory belongs to another installation.")
        if not for_clear and saved.get("binary") != binary:
            raise ValueError(
                "Cache belongs to a different Squid binary. Select an empty cache directory or explicitly clear the owned cache first."
            )
    elif any(path.iterdir()):
        raise ValueError(
            "Refusing to adopt a nonempty cache directory. Choose an empty directory or perform a verified migration."
        )
    else:
        atomic(marker, json.dumps(expected))
    return path


class Backend:
    def __init__(self, store, c, owner):
        self.store, self.c, self.owner = store, c, owner

    def compose(self, *args, folder=None, timeout=120):
        return run(
            [
                "docker",
                "compose",
                "-p",
                "foundry-cache-" + self.owner["id"][:12],
                "-f",
                (folder or self.store.generation()) / "compose.yml",
                *args,
            ],
            timeout=timeout,
        )

    def validate(self, c, folder):
        if c["backend"] == "docker":
            run(["docker", "info", "--format", "{{.ServerVersion}}"])
            self.compose("config", "-q", folder=folder)
            self.compose(
                "run",
                "--rm",
                "--no-deps",
                "--entrypoint",
                "squid",
                "squid",
                "-k",
                "parse",
                folder=folder,
            )
        else:
            binary = native_binary(c)
            import re

            if not re.search(r"Version (6|7)[.]", run([binary, "-v"]).stdout):
                raise ValueError("Only Squid 6 and 7 have supported configurations.")
            run([binary, "-f", folder / "squid.conf", "-k", "parse"])

    def installation_state(self):
        value = {"id": self.owner["id"], "backend": self.c["backend"]}
        if self.c["backend"] == "native":
            value.update(
                {
                    "cache_dir": str(cache_path(self.store, self.c)),
                    "binary": native_binary(self.c),
                }
            )
        return value

    def initialize(self):
        for name in ("cache", "logs"):
            (self.store.root / name).mkdir(exist_ok=True)
        if self.c["backend"] == "docker":
            self.compose("pull", timeout=300)
            self.compose(
                "run",
                "--rm",
                "--no-deps",
                "--entrypoint",
                "sh",
                "squid",
                "-c",
                "mkdir -p /var/spool/squid /var/log/squid && chown proxy:proxy /var/spool/squid /var/log/squid && squid -N -z -f /etc/squid/squid.conf",
                timeout=120,
            )
        else:
            claim_cache(self.store, self.c, self.owner)
            binary = native_binary(self.c)
            run(
                [binary, "-f", self.store.generation() / "squid.conf", "-N", "-z"],
                timeout=120,
            )
        atomic(
            self.store.root / "installed.json",
            json.dumps(self.installation_state()) + "\n",
        )

    def docker_running(self):
        return bool(
            self.compose("ps", "--status", "running", "-q", "squid").stdout.strip()
        )

    def start_docker(self):
        self.compose("up", "-d", "--remove-orphans")

    def stop_docker(self):
        self.compose("stop", "--timeout", "10")

    def logs(self, follow=False):
        if self.c["backend"] == "docker":
            args = [
                "docker",
                "compose",
                "-p",
                "foundry-cache-" + self.owner["id"][:12],
                "-f",
                str(self.store.generation() / "compose.yml"),
                "exec",
                "-T",
                "squid",
                "tail",
                "-f" if follow else "-n",
                "30",
                "/var/log/squid/access.log",
            ]
            return subprocess.call(args)
        path = self.store.root / "logs" / "access.log"
        if not path.exists():
            print("No requests recorded.")
            return 0
        import time

        with path.open(encoding="utf-8", errors="replace") as stream:
            if not follow:
                from collections import deque

                print("".join(deque(stream, maxlen=30)), end="")
                return 0
            while True:
                line = stream.readline()
                if line:
                    print(line, end="", flush=True)
                else:
                    time.sleep(0.2)

    def log_lines(self):
        if self.c["backend"] == "docker":
            args = [
                "docker",
                "compose",
                "-p",
                "foundry-cache-" + self.owner["id"][:12],
                "-f",
                str(self.store.generation() / "compose.yml"),
                "exec",
                "-T",
                "squid",
                "cat",
                "/var/log/squid/access.log",
            ]
            with subprocess.Popen(
                args,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
            ) as child:
                yield from child.stdout
                if child.wait() != 0:
                    raise ValueError(
                        "Could not read owned Docker logs; start this installation first."
                    )
        else:
            path = self.store.root / "logs" / "access.log"
            if path.exists():
                with path.open(encoding="utf-8", errors="replace") as stream:
                    yield from stream

    def cache_size(self):
        if self.c["backend"] == "docker":
            text = self.compose(
                "exec", "-T", "squid", "du", "-sk", "/var/spool/squid"
            ).stdout
            return int(text.split()[0]) * 1024
        root = cache_path(self.store, self.c)
        return sum(
            path.stat().st_size
            for path in root.rglob("*")
            if path.is_file() and not path.is_symlink()
        )

    def free_disk(self):
        if self.c["backend"] == "docker":
            text = self.compose(
                "exec", "-T", "squid", "df", "-Pk", "/var/spool/squid"
            ).stdout
            return int(text.splitlines()[-1].split()[3]) * 1024
        return shutil.disk_usage(cache_path(self.store, self.c)).free
