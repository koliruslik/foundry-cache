"""Interactive setup and launch using the same locked commands as the CLI."""

import json
import os
from pathlib import Path
import subprocess

from .browser import custom_executable, executable, pick_executable
from .config import origin
from .runtime import health
from .storage import atomic


class Menu:
    """Keep prompts outside operation locks and store local launch preferences."""

    def __init__(self, store, command):
        self.store = store
        self.command = command
        self.preferences = store.root / "menu.json"

    def ask(self, prompt, default=""):
        suffix = f" [{default}]" if default else ""
        return input(f"{prompt}{suffix}: ").strip() or default

    def yes(self, prompt, default=False):
        while True:
            value = self.ask(prompt + (" [Y/n]" if default else " [y/N]")).lower()
            if not value:
                return default
            if value in ("y", "yes"):
                return True
            if value in ("n", "no"):
                return False
            print("Enter y or n.")

    def number(self, prompt, default, minimum, maximum):
        while True:
            value = self.ask(prompt, str(default))
            if (
                value.isascii()
                and value.isdecimal()
                and minimum <= int(value) <= maximum
            ):
                return int(value)
            print(f"Enter a number from {minimum} to {maximum}.")

    def saved(self):
        try:
            value = json.loads(self.preferences.read_text(encoding="utf-8"))
            if not isinstance(value, dict):
                return {}
            saved = {k: v for k, v in value.items() if isinstance(v, str)}
            if saved.get("browser") not in (
                "vivaldi",
                "chrome",
                "edge",
                "custom",
                "manual",
            ):
                saved.pop("browser", None)
            return saved
        except (FileNotFoundError, ValueError):
            return {}

    def remember(self, **values):
        with self.store.lock():
            saved = self.saved()
            saved.update(values)
            atomic(self.preferences, json.dumps(saved, ensure_ascii=False) + "\n")

    def run(self, *args):
        result = self.command(["--home", str(self.store.root), *map(str, args)])
        if result:
            raise ValueError("Command failed. Check the message above.")

    def stopped(self):
        if health(self.store):
            if not self.yes("Cache is running. Stop it to edit settings?"):
                print("Cancelled.")
                return False
            self.run("stop")
        return True

    def settings(self):
        c = self.store.load()
        fresh = not (self.store.root / "current.json").exists()
        proxy = self.number(
            "Proxy port", 13128 if fresh else c["proxy_port"], 1024, 65535
        )
        pac = self.number("PAC port", 18089 if fresh else c["pac_port"], 1024, 65535)
        while pac == proxy:
            print("PAC and proxy ports must differ.")
            pac = self.number(
                "PAC port", 18089 if proxy != 18089 else 18090, 1024, 65535
            )
        quota = self.number(
            "Cache size in GiB", max(1, c["quota_mib"] // 1024), 1, 1024
        )
        print(f"Proxy: {proxy}; PAC: {pac}; cache quota: {quota} GiB.")
        if not self.yes("Save these settings?", default=True) or not self.stopped():
            return False
        self.run(
            "config",
            "--proxy-port",
            proxy,
            "--pac-port",
            pac,
            "--quota-mib",
            quota * 1024,
            "--max-object-mib",
            min(c["max_object_mib"], quota * 1024),
        )
        return True

    def add_campaign(self):
        print("Use the HTTP server address, for example http://host:30000 (no /game).")
        while True:
            value = self.ask("Campaign URL (blank cancels)")
            if not value:
                return None
            try:
                url = origin(value)
                break
            except ValueError as error:
                print(error)
        name = self.ask("Campaign name", "Campaign")
        if not self.yes(f"Save {name} at {url}?", default=True) or not self.stopped():
            return None
        self.run("add", url, "--name", name)
        self.remember(campaign=url)
        return url

    def choose_campaign(self):
        servers = self.store.load()["servers"]
        if not servers:
            return self.add_campaign()
        if len(servers) == 1:
            return servers[0]["origin"]
        selected = self.saved().get("campaign")
        default = next(
            (i for i, s in enumerate(servers, 1) if s["origin"] == selected), 1
        )
        for i, server in enumerate(servers, 1):
            print(f"{i}. {server['name'] or 'Campaign'} - {server['origin']}")
        choice = self.number("Campaign", default, 1, len(servers))
        url = servers[choice - 1]["origin"]
        self.remember(campaign=url)
        return url

    def choose_browser(self):
        names = ("vivaldi", "chrome", "edge")
        for i, name in enumerate(names, 1):
            print(
                f"{i}. {name.title()}" + ("" if executable(name) else " (not detected)")
            )
        print(
            "4. Other Chromium browser (.exe)\n5. Cache only (browser configured manually)\n0. Cancel"
        )
        selected = self.saved().get("browser", "vivaldi")
        defaults = {name: i for i, name in enumerate((*names, "custom", "manual"), 1)}
        default = defaults.get(selected, 1)
        choice = self.number("Browser", default, 0, 5)
        if choice == 0:
            return False
        if choice == 5:
            self.remember(browser="manual", browser_exe="", profile_dir="")
            self.manual_browser_help()
            return True
        name = names[choice - 1] if choice <= 3 else "custom"
        binary = ""
        if name != "custom" and not executable(name):
            print("Browser not detected.")
            if not self.yes("Choose its .exe manually?", default=True):
                return False
            name = "custom"
        if name == "custom":
            print(
                "Select a Chromium-compatible browser. Firefox automatic PAC setup is unsupported."
            )
            chosen = (
                pick_executable()
                if self.yes("Open a file picker?", default=True)
                else None
            )
            while True:
                value = chosen or self.ask("Browser .exe path (blank cancels)")
                if not value:
                    return False
                try:
                    binary = custom_executable(value)
                    break
                except ValueError as error:
                    print(error)
                    chosen = None
        profile = ""
        if self.yes(
            "Use your existing browser profile instead of a separate cache profile?"
        ):
            print(
                "Fully close this browser before launching so it accepts the PAC flag."
            )
            suffix = {
                "vivaldi": "Vivaldi/User Data",
                "chrome": "Google/Chrome/User Data",
                "edge": "Microsoft/Edge/User Data",
            }.get(name)
            default_path = (
                str(Path(os.environ.get("LOCALAPPDATA", "")) / suffix) if suffix else ""
            )
            while True:
                profile = self.ask(
                    "Browser User Data folder (not its Default subfolder)", default_path
                )
                if Path(profile).is_absolute() and Path(profile).is_dir():
                    profile = str(Path(profile).resolve())
                    break
                print("Choose an existing absolute User Data directory.")
                if not self.yes("Try another folder?", default=True):
                    return False
        self.remember(browser=name, profile_dir=profile, browser_exe=binary)
        print(f"Saved browser: {name.title()}.")
        return True

    def start_campaign(self):
        if not (self.store.root / "installed.json").exists():
            print("First setup is required. Choose option 1.")
            return
        url = self.choose_campaign()
        if not url:
            return
        if not self.saved().get("browser") and not self.choose_browser():
            return
        self.remember(campaign=url)
        self.launch_saved(url)

    def manual_browser_help(self):
        pac = f"http://127.0.0.1:{self.store.load()['pac_port']}/proxy.pac"
        print("Cache-only mode: open Foundry yourself using your configured browser.")
        print(f'Add this to a Chromium browser shortcut: --proxy-pac-url="{pac}"')
        print(
            "First-time or changed PAC flags require a full browser exit and relaunch."
        )
        print("Daily cache-only launches do not open, close or restart your browser.")

    def quick_start(self):
        if not (self.store.root / "installed.json").exists():
            raise ValueError("Open Foundry Cache.cmd and complete First setup first.")
        servers = self.store.load()["servers"]
        saved = self.saved()
        url = saved.get("campaign")
        if url not in {s["origin"] for s in servers}:
            url = servers[0]["origin"] if len(servers) == 1 else None
        if not url or not saved.get("browser"):
            raise ValueError(
                "Open Foundry Cache.cmd, choose a browser/mode and start a campaign once."
            )
        self.launch_saved(url)

    def launch_saved(self, url):
        saved = self.saved()
        self.run("start")
        if saved["browser"] == "manual":
            self.manual_browser_help()
            print(f"Campaign: {url}")
            return
        args = ["browser", "--browser", saved["browser"], "--launch", "--url", url]
        if saved["browser"] == "custom":
            args += ["--executable", saved.get("browser_exe", "")]
        if saved.get("profile_dir"):
            args += ["--profile-dir", saved["profile_dir"]]
        self.run(*args)

    def setup(self):
        print("First setup: portable native cache, campaign and browser.")
        if not self.yes("Configure ports and cache size?", default=True):
            if not (self.store.root / "current.json").exists():
                if not self.stopped():
                    return
                self.run("config", "--proxy-port", 13128, "--pac-port", 18089)
        elif not self.settings():
            return
        if not (self.store.root / "installed.json").exists():
            print("Installation may download Squid and requires internet access.")
            if (
                not self.yes("Install the native cache now?", default=True)
                or not self.stopped()
            ):
                return
            self.run("install", "--backend", "native")
        else:
            print("Existing installation retained.")
        if not self.store.load()["servers"] or self.yes("Add another campaign?"):
            if not self.add_campaign():
                return
        if not self.choose_browser():
            return
        if self.yes("Start cache and open the campaign now?", default=True):
            self.start_campaign()

    def show(self):
        actions = {
            "1": self.setup,
            "2": self.add_campaign,
            "3": self.choose_browser,
            "4": self.start_campaign,
            "5": lambda: (self.run("status"), self.run("doctor")),
            "6": lambda: self.run("stats"),
            "7": self.settings,
            "8": lambda: self.run("stop"),
            "9": lambda: self.run("logs"),
        }
        while True:
            print("\nFoundry Cache - quick menu")
            saved = self.saved()
            print(f"Browser: {saved.get('browser', 'not selected')}")
            print(
                "1. First setup\n2. Add campaign\n3. Choose browser\n4. Start campaign"
            )
            print("5. Status and diagnostics\n6. Cache statistics\n7. Settings")
            print("8. Stop cache\n9. Show logs\n0. Exit menu (cache keeps running)")
            try:
                choice = self.ask("Choose a number", "4")
                if choice == "0":
                    return 0
                if choice not in actions:
                    print("Choose a number from 0 to 9.")
                    continue
                try:
                    actions[choice]()
                except (
                    ValueError,
                    OSError,
                    KeyError,
                    subprocess.CalledProcessError,
                ) as error:
                    print(f"Error: {error}")
            except (EOFError, KeyboardInterrupt):
                print("\nMenu closed. A running cache remains running.")
                return 0
