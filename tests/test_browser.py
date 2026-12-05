import contextlib
import io
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from foundrycache.browser import launch_command, system_pac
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
