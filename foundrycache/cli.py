"""Command-line orchestration for the existing Foundry cache implementation."""

import argparse
import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from . import __version__
from .backends import Backend, cache_path, claim_cache, check_ports, native_binary, run
from .browser import create_shortcut, launch_command, system_pac
from .config import origin, validate
from .diagnostics import doctor, statistics, test_asset
from .native import install_portable
from .runtime import ensure_stopped, health, launch, owner, serve, stop
from .storage import Store


def default_home():
    if os.environ.get("FOUNDRY_CACHE_HOME"):
        return Path(os.environ["FOUNDRY_CACHE_HOME"])
    if os.name == "nt" and os.environ.get("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "FoundryCache"
    return Path.home() / ".foundry-cache"


def size_mib(text):
    import re

    match = re.fullmatch(r"(\d+)(MiB|GiB|MB|GB)?", text, re.I)
    if not match:
        raise argparse.ArgumentTypeError(
            "Use a positive size such as 50GB or 51200MiB."
        )
    value = int(match[1])
    if (match[2] or "MiB").lower() in ("gb", "gib"):
        value *= 1024
    return value


def parser():
    p = argparse.ArgumentParser(
        prog="foundry-cache",
        description="Manage an authorized local HTTP Foundry asset cache.",
    )
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument(
        "--home",
        type=Path,
        default=default_home(),
        help="Independent installation/state directory.",
    )
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser(
        "menu", help="Interactive setup, campaign selection and browser launch."
    )
    sub.add_parser(
        "quickstart",
        help="Start the saved campaign or cache-only mode without prompts.",
    )
    for name in ("start", "stop", "restart", "status", "list", "stats", "_serve"):
        sub.add_parser(name, help=argparse.SUPPRESS if name == "_serve" else None)
    install = sub.add_parser(
        "install", help="Install portable Squid or prepare the Docker backend."
    )
    install.add_argument("--backend", choices=("native", "docker"))
    install.add_argument("--squid-bin")
    install.add_argument(
        "--msi", type=Path, help="Offline pinned Squid 7.8 MSI; hash is verified."
    )
    add = sub.add_parser(
        "add", help="Register an HTTP origin and explicit static-resource prefixes."
    )
    add.add_argument("url")
    add.add_argument("--name", default="")
    add.add_argument("--path", action="append", dest="paths")
    sub.add_parser("remove").add_argument("url")
    config = sub.add_parser("config", help="Show or update settings while stopped.")
    config.add_argument("--backend", choices=("native", "docker"))
    config.add_argument("--proxy-port", type=int)
    config.add_argument("--pac-port", type=int)
    config.add_argument("--quota-mib", "--max-size", dest="quota_mib", type=size_mib)
    config.add_argument("--max-object-mib", type=int)
    config.add_argument("--squid-bin")
    config.add_argument(
        "--cache-dir",
        type=Path,
        help="Empty native cache directory; old caches are preserved, not automatically migrated.",
    )
    logs = sub.add_parser("logs")
    logs.add_argument("--follow", action="store_true")
    doc = sub.add_parser("doctor")
    doc.add_argument("--check-upstream", action="store_true")
    test = sub.add_parser(
        "test", help="Stream an authorized asset twice; does not follow redirects."
    )
    test.add_argument("url")
    test.add_argument(
        "--bytes",
        dest="limit",
        type=int,
        help="Optional range probe; not a full caching test.",
    )
    browser = sub.add_parser(
        "browser", help="Preview PAC setup or explicitly launch an isolated browser."
    )
    browser.add_argument(
        "--browser", choices=("vivaldi", "chrome", "edge", "custom"), default="vivaldi"
    )
    browser.add_argument(
        "--executable", type=Path, help="Custom Chromium-compatible browser .exe."
    )
    browser.add_argument("--launch", action="store_true")
    browser.add_argument("--app-id")
    browser.add_argument("--url", help="Open a registered campaign HTTP origin.")
    browser.add_argument(
        "--profile-dir",
        type=Path,
        help="Explicit profile directory; existing Chromium processes may need a full restart.",
    )
    browser.add_argument(
        "--shortcut",
        type=Path,
        help="Preview creation of a new Windows .lnk; never overwrites.",
    )
    browser.add_argument("--system-pac", action="store_true")
    browser.add_argument("--restore", action="store_true")
    browser.add_argument("--confirm", action="store_true")
    for name in ("clear", "uninstall"):
        item = sub.add_parser(name)
        item.add_argument("--confirm", action="store_true")
    sub.add_parser(
        "update",
        help="Verify/reinstall the pinned backend without deleting cache; CLI updates are manual.",
    )
    return p


def save_config(store, c, previous):
    ensure_stopped(store)
    c = validate(c)
    identity = None
    try:
        identity = owner(store)
    except ValueError:
        pass
    validator = (
        Backend(store, c, identity).validate
        if (identity and (store.root / "installed.json").exists())
        else None
    )
    store.save(c, validator=validator, expected=previous)
    print(
        "Saved atomically. Start applies the selected configuration; cached resources were preserved."
    )


def main(argv=None):
    args = parser().parse_args(argv)
    store = Store(args.home)
    if args.cmd == "_serve":
        serve(store)
        return 0
    if args.cmd in (
        "menu",
        "quickstart",
        "logs",
        "status",
        "list",
        "stats",
        "doctor",
        "test",
    ):
        return dispatch(args, store)
    with store.lock(".operation.lock"):
        return dispatch(args, store)


def dispatch(args, store):
    if args.cmd in ("menu", "quickstart"):
        from .menu import Menu

        menu = Menu(store, main)
        if args.cmd == "menu":
            return menu.show()
        menu.quick_start()
        return 0
    previous = store.state()
    c = copy.deepcopy(previous["config"])
    if args.cmd == "config":
        changed = False
        for key in (
            "backend",
            "proxy_port",
            "pac_port",
            "quota_mib",
            "max_object_mib",
            "squid_bin",
            "cache_dir",
        ):
            value = getattr(args, key)
            if value is not None:
                c[key] = (
                    str(Path(value).absolute())
                    if key in ("cache_dir", "squid_bin")
                    else value
                )
                changed = True
        if changed:
            save_config(store, c, previous)
        else:
            print(json.dumps(c, indent=2))
    elif args.cmd in ("add", "remove"):
        url = origin(args.url)
        servers = {s["origin"]: s for s in c["servers"]}
        if args.cmd == "remove":
            servers.pop(url, None)
        else:
            entry = servers.get(
                url, {"origin": url, "name": args.name, "paths": ["/assets/"]}
            )
            if args.name:
                entry["name"] = args.name
            if args.paths:
                entry["paths"] = sorted(set(entry["paths"] + args.paths))
            servers[url] = entry
        c["servers"] = list(servers.values())
        save_config(store, c, previous)
    elif args.cmd == "list":
        print(json.dumps(c["servers"], indent=2))
    elif args.cmd in ("install", "update"):
        ensure_stopped(store)
        if args.cmd == "install":
            if args.backend:
                c["backend"] = args.backend
            if args.squid_bin:
                c["squid_bin"] = str(Path(args.squid_bin).resolve())
        c = validate(c)
        check_ports(c)
        identity = owner(store, create=True)
        if c["backend"] == "native":
            if c["squid_bin"]:
                native_binary(c)
            else:
                c["squid_bin"] = str(
                    install_portable(store.root, getattr(args, "msi", None))
                )
        store.root.mkdir(parents=True, exist_ok=True)
        (store.root / "cache").mkdir(exist_ok=True)
        (store.root / "logs").mkdir(exist_ok=True)
        backend = Backend(store, c, identity)
        store.save(c, validator=backend.validate, expected=previous)
        backend.initialize()
        print("Installed. Existing caches and services were not adopted or changed.")
        if args.cmd == "update":
            print(
                "Pinned backend verified. Replace the CLI executable using a verified release checksum to upgrade the CLI."
            )
    elif args.cmd in ("start", "restart"):
        if args.cmd == "restart":
            stop(store)
        launch(store)
    elif args.cmd == "stop":
        stop(store)
    elif args.cmd == "status":
        identity = None
        try:
            identity = owner(store)["id"]
        except ValueError:
            pass
        print(
            json.dumps(
                {
                    "backend": c["backend"],
                    "owned": identity is not None,
                    "runtime": health(store),
                },
                indent=2,
            )
        )
    elif args.cmd == "logs":
        return Backend(store, c, owner(store)).logs(args.follow)
    elif args.cmd == "stats":
        backend = Backend(store, c, owner(store))
        result = statistics(backend.log_lines())
        result.update(
            {
                "backend": c["backend"],
                "servers": len(c["servers"]),
                "quota_mib": c["quota_mib"],
                "cache_size_bytes": backend.cache_size(),
                "per_server_requests": None,
                "free_disk_bytes": backend.free_disk(),
                "runtime_healthy": health(store) is not None,
                "cache_directory": str(cache_path(store, c))
                if c["backend"] == "native"
                else "docker-volume:foundry-cache-"
                + owner(store)["id"][:12]
                + "_cache",
            }
        )
        print(json.dumps(result, indent=2))
    elif args.cmd == "doctor":
        result = doctor(store, args.check_upstream)
        print(json.dumps(result, indent=2))
        return 0 if all(x["ok"] for x in result["checks"]) else 1
    elif args.cmd == "test":
        if args.limit is not None and args.limit <= 0:
            raise ValueError("--bytes must be positive.")
        print(json.dumps(test_asset(c, args.url, args.limit), indent=2))
    elif args.cmd == "browser":
        if args.system_pac or args.restore:
            system_pac(store, args.restore, args.confirm)
        elif args.shortcut:
            create_shortcut(
                store, args.browser, args.shortcut, args.confirm, args.executable
            )
        elif args.launch:
            if not health(store):
                raise ValueError("Start this installation before launching a browser.")
            command = launch_command(
                store, args.browser, args.app_id, args.profile_dir, args.executable
            )
            if args.url:
                url = origin(args.url)
                if not any(s["origin"] == url for s in c["servers"]):
                    raise ValueError("Add the campaign origin before opening it.")
                command.append(url)
            subprocess.Popen(command)
            print(
                "Browser launch requested with PAC. Fully restart existing browser processes if they ignore the PAC flag."
            )
        else:
            print(f'--proxy-pac-url="http://127.0.0.1:{c["pac_port"]}/proxy.pac"')
            print(
                "Use --launch for an isolated browser profile. Existing Chromium processes can ignore new launch flags."
            )
            print(
                "For an installed PWA, fully exit its owning browser and apply the PAC flag to that browser's first launch."
            )
    elif args.cmd in ("clear", "uninstall"):
        ensure_stopped(store)
        identity = owner(store)
        if (store.root / "system-proxy-backup.json").exists():
            raise ValueError(
                "Restore system proxy settings before removing or clearing this installation."
            )
        if not args.confirm:
            print(
                "Scope: this installation only. "
                + (
                    "Delete cached resources; configuration remains."
                    if args.cmd == "clear"
                    else "Remove owned runtime resources; cached resources and configuration remain."
                )
            )
            print("Repeat with --confirm to authorize.")
            return 0
        backend = Backend(store, c, identity)
        if args.cmd == "uninstall":
            if c["backend"] == "docker":
                backend.compose("down")
            (store.root / "installed.json").unlink(missing_ok=True)
            print(
                "Uninstalled. Cache and configuration were preserved; no global dependencies were removed."
            )
        elif c["backend"] == "docker":
            backend.compose("down")
            volume = "foundry-cache-" + identity["id"][:12] + "_cache"
            metadata = json.loads(run(["docker", "volume", "inspect", volume]).stdout)[
                0
            ]
            if (
                metadata.get("Labels", {}).get("com.docker.compose.project")
                != "foundry-cache-" + identity["id"][:12]
            ):
                raise ValueError("Cache volume ownership could not be verified.")
            run(["docker", "volume", "rm", volume])
            backend.initialize()
        else:
            path = cache_path(store, c)
            if path == store.root or store.root.is_relative_to(path):
                raise ValueError("Unsafe cache path.")
            claim_cache(store, c, identity, for_clear=True)
            shutil.rmtree(path)
            path.mkdir()
            backend.initialize()
    return 0


def entrypoint():
    try:
        return main()
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        return 130
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
