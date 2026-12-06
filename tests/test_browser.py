import contextlib
import io
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from foundrycache.browser import (
    custom_executable,
    launch_command,
    pick_executable,
    system_pac,
)
from foundrycache.storage import Store


class BrowserTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = Store(self.temp.name)
        self.store.save({})

    def test_launch_uses_owned_profile_and_explicit_pac(self):
        with patch("foundrycache.browser.executable", return_value="browser.exe"):
            args = launch_command(self.store, "vivaldi")
        self.assertIn(
            "--user-data-dir=" + str(self.store.root / "browser-profiles" / "vivaldi"),
            args,
        )
        self.assertIn("--proxy-pac-url=http://127.0.0.1:8089/proxy.pac", args)

    def test_custom_browser_supports_quoted_paths_and_distinct_owned_profiles(self):
        binaries = []
        for directory in ("Browser A & tools", "Browser B"):
            folder = self.store.root / directory
            folder.mkdir()
            binary = folder / "browser.exe"
            binary.touch()
            binaries.append(binary)
        first = launch_command(self.store, "custom", executable_path=f'"{binaries[0]}"')
        second = launch_command(self.store, "custom", executable_path=binaries[1])
        self.assertEqual(first[0], str(binaries[0]))
        self.assertNotEqual(first[1], second[1])
        self.assertIn("--proxy-pac-url=http://127.0.0.1:8089/proxy.pac", first)

    def test_invalid_custom_paths_do_not_fall_back_to_default_browser(self):
        invalid = self.store.root / "browser.cmd"
        invalid.touch()
        for path in (invalid, self.store.root / "missing.exe", Path("browser.exe")):
            with self.subTest(path=path), self.assertRaises(ValueError):
                custom_executable(path)
        with self.assertRaisesRegex(ValueError, "--browser custom"):
            launch_command(self.store, "chrome", executable_path=str(invalid))

    def test_file_picker_cancellation_or_missing_powershell_returns_to_text_input(self):
        with (
            patch("foundrycache.browser.os", SimpleNamespace(name="nt")),
            patch(
                "foundrycache.browser.subprocess.run",
                return_value=SimpleNamespace(stdout=""),
            ) as run,
        ):
            self.assertIsNone(pick_executable())
        self.assertIn("-STA", run.call_args.args[0])
        with (
            patch("foundrycache.browser.os", SimpleNamespace(name="nt")),
            patch(
                "foundrycache.browser.subprocess.run",
                side_effect=OSError("not installed"),
            ),
        ):
            self.assertIsNone(pick_executable())

    def registry(self):
        values = {
            "AutoConfigURL": ("http://old.example/proxy.pac", 1),
            "ProxyEnable": (1, 4),
        }
        fail = {"enabled": False}

        class Key:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

        def query(key, name):
            if name not in values:
                raise FileNotFoundError(name)
            return values[name]

        def set_value(key, name, reserved, kind, value):
            if fail["enabled"] and name == "ProxyEnable" and value == 0:
                fail["enabled"] = False
                raise OSError("synthetic registry failure")
            values[name] = (value, kind)

        module = SimpleNamespace(
            HKEY_CURRENT_USER=1,
            KEY_READ=1,
            KEY_SET_VALUE=2,
            REG_SZ=1,
            REG_DWORD=4,
            OpenKey=lambda *args: Key(),
            QueryValueEx=query,
            SetValueEx=set_value,
            DeleteValue=lambda key, name: values.pop(name),
        )
        self.addCleanup(patch.stopall)
        patch.dict("sys.modules", {"winreg": module}).start()
        patch("foundrycache.browser.os", SimpleNamespace(name="nt")).start()
        patch("foundrycache.browser.notify_proxy").start()
        return values, fail

    def test_preview_does_not_change_registry(self):
        values, _ = self.registry()
        before = values.copy()
        with contextlib.redirect_stdout(io.StringIO()):
            system_pac(self.store)
        self.assertEqual(values, before)
        self.assertFalse((self.store.root / "system-proxy-backup.json").exists())

    def test_authorized_change_can_restore_exact_values(self):
        values, _ = self.registry()
        before = values.copy()
        with contextlib.redirect_stdout(io.StringIO()):
            system_pac(self.store, confirm=True)
            self.assertEqual(values["ProxyEnable"], (0, 4))
            system_pac(self.store, restore=True, confirm=True)
        self.assertEqual(values, before)
        self.assertFalse((self.store.root / "system-proxy-backup.json").exists())

    def test_external_change_prevents_restore(self):
        values, _ = self.registry()
        with contextlib.redirect_stdout(io.StringIO()):
            system_pac(self.store, confirm=True)
        values["ProxyEnable"] = (1, 4)
        with self.assertRaises(ValueError):
            system_pac(self.store, restore=True, confirm=True)
        self.assertEqual(values["ProxyEnable"], (1, 4))

    def test_partial_failure_rolls_back_values(self):
        values, fail = self.registry()
        before = values.copy()
        fail["enabled"] = True
        with self.assertRaises(OSError):
            system_pac(self.store, confirm=True)
        self.assertEqual(values, before)
        self.assertFalse((self.store.root / "system-proxy-backup.json").exists())
