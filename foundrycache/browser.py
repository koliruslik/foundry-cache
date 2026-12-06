"""Browser commands with isolated profiles and reversible explicit system PAC opt-in."""

import json
import hashlib
import os
from pathlib import Path
import shutil
import subprocess

from .storage import atomic


def executable(name):
    names = {"vivaldi": "vivaldi.exe", "chrome": "chrome.exe", "edge": "msedge.exe"}
    if name not in names:
        raise ValueError("Choose vivaldi, chrome or edge.")
    candidates = [shutil.which(names[name]) or ""]
    if os.name == "nt":
        import winreg

        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                key_path = (
                    r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"
                    + chr(92)
                    + names[name]
                )
                with winreg.OpenKey(hive, key_path) as key:
                    candidates.append(winreg.QueryValueEx(key, "")[0])
            except OSError:
                pass
    roots = [
        os.environ.get(k, "")
        for k in ("LOCALAPPDATA", "PROGRAMFILES", "PROGRAMFILES(X86)")
    ]
    suffixes = {
        "vivaldi": ["Vivaldi/Application/vivaldi.exe"],
        "chrome": ["Google/Chrome/Application/chrome.exe"],
        "edge": ["Microsoft/Edge/Application/msedge.exe"],
    }
    candidates += [str(Path(r) / s) for r in roots if r for s in suffixes[name]]
    return next(
        (str(Path(p).resolve()) for p in candidates if p and Path(p).is_file()), None
    )


def custom_executable(value):
    """Validate an explicitly selected Windows executable without invoking a shell."""
    path = Path(str(value).strip().strip('"'))
    if (
        not path.is_absolute()
        or path.suffix.lower() != ".exe"
        or not path.is_file()
        or any(ord(c) < 32 for c in str(path))
    ):
        raise ValueError("Choose an existing absolute path to a browser .exe file.")
    return str(path.resolve())


def pick_executable():
    """Offer a Windows file picker; cancellation or unavailable UI falls back to text."""
    if os.name != "nt":
        return None
    script = (
        "[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false); "
        "Add-Type -AssemblyName System.Windows.Forms; "
        "$dialog=New-Object System.Windows.Forms.OpenFileDialog; "
        "$dialog.Title='Select a Chromium-compatible browser'; "
        "$dialog.Filter='Applications (*.exe)|*.exe'; "
        "$dialog.CheckFileExists=$true; "
        "try { if ($dialog.ShowDialog() -eq 'OK') { [Console]::Write($dialog.FileName) } } "
        "finally { $dialog.Dispose() }"
    )
    try:
        result = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-STA",
                "-WindowStyle",
                "Hidden",
                "-Command",
                script,
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
            timeout=180,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip() or None


def launch_command(store, name, app_id=None, profile_dir=None, executable_path=None):
    if executable_path and name != "custom":
        raise ValueError("Use --browser custom with --executable.")
    binary = (
        custom_executable(executable_path or "")
        if name == "custom"
        else executable(name)
    )
    if not binary:
        raise ValueError(
            "Browser not found. Use the printed PAC flag with your browser executable."
        )
    pac = f"http://127.0.0.1:{store.load()['pac_port']}/proxy.pac"
    profile_name = name
    if name == "custom":
        profile_name += "-" + hashlib.sha256(binary.encode("utf-8")).hexdigest()[:12]
    profile = (
        Path(profile_dir).resolve()
        if profile_dir
        else store.root / "browser-profiles" / profile_name
    )
    args = [binary, "--user-data-dir=" + str(profile), "--proxy-pac-url=" + pac]
    if app_id:
        if not app_id.isascii() or not app_id.isalpha() or len(app_id) != 32:
            raise ValueError("A Chromium app id must contain 32 ASCII letters.")
        args += ["--app-id=" + app_id]
    return args


def system_pac(store, restore=False, confirm=False):
    if os.name != "nt":
        raise ValueError("System PAC integration is Windows-only.")
    import winreg

    location = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
    backup = store.root / "system-proxy-backup.json"
    desired = f"http://127.0.0.1:{store.load()['pac_port']}/proxy.pac"
    if not confirm:
        print(
            "Scope: current Windows user's system proxy settings; applications using those settings are affected."
        )
        print(
            "Action: "
            + (
                "restore saved AutoConfigURL and ProxyEnable values."
                if restore
                else "set AutoConfigURL to this installation and disable the manual proxy."
            )
        )
        print(
            "Repeat with --confirm to authorize. Browsers may require a full restart."
        )
        return
    with winreg.OpenKey(
        winreg.HKEY_CURRENT_USER, location, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE
    ) as key:

        def read(name):
            try:
                value, kind = winreg.QueryValueEx(key, name)
                return {"value": value, "kind": kind}
            except FileNotFoundError:
                return None

        if restore:
            if not backup.exists():
                raise ValueError("No system proxy backup exists.")
            saved = json.loads(backup.read_text())
            if read("ProxyEnable") != {"value": 0, "kind": winreg.REG_DWORD} or read(
                "AutoConfigURL"
            ) != {
                "value": saved["applied"],
                "kind": winreg.REG_SZ,
            }:
                raise ValueError(
                    "Proxy settings changed outside this CLI; refusing to overwrite them."
                )
            values = saved["values"]
        else:
            if backup.exists():
                raise ValueError(
                    "A proxy backup already exists. Restore it before changing settings again."
                )
            values = {name: read(name) for name in ("AutoConfigURL", "ProxyEnable")}
            atomic(backup, json.dumps({"applied": desired, "values": values}) + "\n")
            values = {
                "AutoConfigURL": {"value": desired, "kind": winreg.REG_SZ},
                "ProxyEnable": {"value": 0, "kind": winreg.REG_DWORD},
            }
        previous = {name: read(name) for name in ("AutoConfigURL", "ProxyEnable")}

        def write(entries):
            for name, entry in entries.items():
                if entry is None:
                    try:
                        winreg.DeleteValue(key, name)
                    except FileNotFoundError:
                        pass
                else:
                    winreg.SetValueEx(key, name, 0, entry["kind"], entry["value"])

        try:
            write(values)
        except OSError:
            write(previous)
            if not restore:
                backup.unlink()
            raise
        if restore:
            backup.unlink()
    notify_proxy()
    print(
        "System proxy settings "
        + ("restored." if restore else "updated; backup saved.")
    )


def notify_proxy():
    import ctypes

    ctypes.windll.Wininet.InternetSetOptionW(None, 39, None, 0)
    ctypes.windll.Wininet.InternetSetOptionW(None, 37, None, 0)


def create_shortcut(store, name, path, confirm=False, executable_path=None):
    if os.name != "nt":
        raise ValueError("Windows shortcuts are supported only on Windows.")
    path = Path(path).resolve()
    if path.suffix.lower() != ".lnk" or path.exists():
        raise ValueError(
            "Choose a new .lnk path. Existing shortcuts are never overwritten."
        )
    args = launch_command(store, name, executable_path=executable_path)
    if not confirm:
        print(
            "Create a new shortcut using an isolated browser profile; existing shortcuts stay unchanged."
        )
        print("Repeat with --confirm to authorize creation.")
        return
    script = "$d=$env:FOUNDRY_CACHE_SHORTCUT | ConvertFrom-Json; $w=New-Object -ComObject WScript.Shell; $s=$w.CreateShortcut($d.path); $s.TargetPath=$d.binary; $s.Arguments=$d.arguments; $s.Save()"
    payload = json.dumps(
        {
            "path": str(path),
            "binary": args[0],
            "arguments": subprocess.list2cmdline(args[1:]),
        }
    )
    subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-WindowStyle",
            "Hidden",
            "-Command",
            script,
        ],
        check=True,
        env={**os.environ, "FOUNDRY_CACHE_SHORTCUT": payload},
        capture_output=True,
    )
    print("Shortcut created.")
