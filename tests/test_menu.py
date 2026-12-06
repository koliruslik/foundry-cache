import contextlib
import io
import json
import tempfile
import unittest
from unittest.mock import patch

from foundrycache.cli import main
from foundrycache.menu import Menu
from foundrycache.storage import Store


class MenuTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="menu test ")
        self.addCleanup(self.temp.cleanup)
        self.store = Store(self.temp.name)
        self.calls = []
        self.output = io.StringIO()
        self.redirect = contextlib.redirect_stdout(self.output)
        self.redirect.__enter__()
        self.addCleanup(self.redirect.__exit__, None, None, None)
        self.menu = Menu(self.store, self.command)
        for target in ("foundrycache.runtime.health", "foundrycache.runtime.port_open"):
            mocked = patch(target, return_value=None)
            mocked.start()
            self.addCleanup(mocked.stop)

    def command(self, args):
        command = args[2:]
        self.calls.append(command)
        if command[0] == "install":
            (self.store.root / "installed.json").write_text("{}")
            return 0
        if command[0] in ("start", "browser", "stop"):
            return 0
        return main(args)

    def test_first_setup_registers_campaign_and_remembers_browser_without_launch(self):
        answers = [
            "n",
            "y",
            "http://example.invalid:30000",
            "Campaign & friends",
            "y",
            "2",
            "n",
            "n",
        ]
        with (
            patch("builtins.input", side_effect=answers),
            patch("foundrycache.menu.executable", return_value="browser.exe"),
            patch("foundrycache.menu.health", return_value=None),
        ):
            self.menu.setup()
        c = self.store.load()
        self.assertEqual((c["proxy_port"], c["pac_port"]), (13128, 18089))
        self.assertEqual(c["servers"][0]["name"], "Campaign & friends")
        self.assertEqual(self.menu.saved()["browser"], "chrome")
        self.assertFalse(any(c[0] in ("start", "browser") for c in self.calls))

    def test_declining_stop_preserves_running_configuration(self):
        self.store.save({"servers": ["http://example.invalid"]})
        before = self.store.state()
        with (
            patch(
                "builtins.input", side_effect=["http://other.invalid", "New", "y", "n"]
            ),
            patch("foundrycache.menu.health", return_value={"pid": 123}),
        ):
            self.assertIsNone(self.menu.add_campaign())
        self.assertEqual(self.store.state(), before)
        self.assertEqual(self.calls, [])

    def test_start_uses_selected_campaign_and_existing_profile_as_arguments(self):
        self.store.save({"servers": ["http://a.invalid", "http://b.invalid"]})
        (self.store.root / "installed.json").write_text("{}")
        profile = str(self.store.root / "profile with spaces & symbols")
        self.menu.remember(
            browser="edge", profile_dir=profile, campaign="http://b.invalid:80"
        )
        with patch("builtins.input", side_effect=[""]):
            self.menu.start_campaign()
        self.assertEqual(self.calls[0], ["start"])
        self.assertEqual(
            self.calls[1],
            [
                "browser",
                "--browser",
                "edge",
                "--launch",
                "--url",
                "http://b.invalid:80",
                "--profile-dir",
                profile,
            ],
        )

    def test_invalid_inputs_retry_and_declined_settings_do_not_write(self):
        with patch(
            "builtins.input",
            side_effect=["oops", "13128", "13128", "18089", "20", "maybe", "n"],
        ):
            self.assertFalse(self.menu.settings())
        self.assertEqual(self.calls, [])
        self.assertFalse((self.store.root / "current.json").exists())

    def test_menu_does_not_hold_lifecycle_lock_while_prompting(self):
        def answer(prompt):
            with self.store.lock(".operation.lock"):
                return "0"

        with patch("builtins.input", side_effect=answer):
            self.assertEqual(main(["--home", str(self.store.root), "menu"]), 0)

    def test_command_failure_and_eof_return_without_a_traceback(self):
        self.menu.command = lambda args: 1
        with patch("builtins.input", side_effect=["8", EOFError()]):
            self.assertEqual(self.menu.show(), 0)
        self.assertIn("Command failed", self.output.getvalue())

    def test_cancelled_browser_selection_and_corrupt_preferences_are_safe(self):
        self.store.root.mkdir(exist_ok=True)
        self.menu.preferences.write_text(
            json.dumps({"browser": ["invalid"], "profile_dir": 7})
        )
        with (
            patch("builtins.input", side_effect=["0"]),
            patch("foundrycache.menu.executable", return_value=None),
        ):
            self.assertFalse(self.menu.choose_browser())
        self.assertEqual(self.menu.saved(), {})

    def test_existing_profile_choice_is_remembered(self):
        with (
            patch("builtins.input", side_effect=["1", "y", str(self.store.root)]),
            patch("foundrycache.menu.executable", return_value="browser.exe"),
        ):
            self.assertTrue(self.menu.choose_browser())
        self.assertEqual(self.menu.saved()["profile_dir"], str(self.store.root))

    def test_manual_mode_saves_without_discovering_or_launching_a_browser(self):
        self.store.save({"servers": ["http://example.invalid"]})
        (self.store.root / "installed.json").write_text("{}")
        with (
            patch("builtins.input", side_effect=["5"]),
            patch("foundrycache.menu.executable", return_value=None),
        ):
            self.assertTrue(self.menu.choose_browser())
        with patch(
            "builtins.input", side_effect=AssertionError("quickstart must not prompt")
        ):
            self.menu.quick_start()
        self.assertEqual(self.calls, [["start"]])
        self.assertIn(
            '--proxy-pac-url="http://127.0.0.1:8089/proxy.pac"', self.output.getvalue()
        )
        self.assertEqual(self.menu.saved()["browser"], "manual")

    def test_custom_path_is_remembered_and_used_by_prompt_free_quickstart(self):
        self.store.save({"servers": ["http://example.invalid"]})
        (self.store.root / "installed.json").write_text("{}")
        binary = self.store.root / "My browser & portable.exe"
        binary.touch()
        with (
            patch("builtins.input", side_effect=["4", "n", str(binary), "n"]),
            patch("foundrycache.menu.executable", return_value=None),
        ):
            self.assertTrue(self.menu.choose_browser())
        with patch(
            "builtins.input", side_effect=AssertionError("quickstart must not prompt")
        ):
            self.menu.quick_start()
        self.assertEqual(self.menu.saved()["browser_exe"], str(binary))
        self.assertEqual(self.calls[1][-2:], ["--executable", str(binary)])

    def test_file_picker_result_and_undetected_named_browser_use_custom_selection(self):
        binary = self.store.root / "portable.exe"
        binary.touch()
        with (
            patch("builtins.input", side_effect=["1", "y", "y", "n"]),
            patch("foundrycache.menu.executable", return_value=None),
            patch("foundrycache.menu.pick_executable", return_value=str(binary)),
        ):
            self.assertTrue(self.menu.choose_browser())
        self.assertEqual(self.menu.saved()["browser"], "custom")

    def test_quickstart_requires_setup_and_an_unambiguous_campaign_without_prompting(
        self,
    ):
        with self.assertRaisesRegex(ValueError, "First setup"):
            self.menu.quick_start()
        self.store.save({"servers": ["http://a.invalid", "http://b.invalid"]})
        (self.store.root / "installed.json").write_text("{}")
        self.menu.remember(browser="manual")
        with self.assertRaisesRegex(ValueError, "start a campaign once"):
            self.menu.quick_start()
        self.assertEqual(self.calls, [])

    def test_quickstart_reuses_last_selected_campaign(self):
        self.store.save({"servers": ["http://a.invalid", "http://b.invalid"]})
        (self.store.root / "installed.json").write_text("{}")
        self.menu.remember(browser="edge", campaign="http://b.invalid:80")
        with patch(
            "builtins.input", side_effect=AssertionError("quickstart must not prompt")
        ):
            self.menu.quick_start()
        self.assertEqual(self.calls[1][-2:], ["--url", "http://b.invalid:80"])

    def test_browser_url_rejects_unregistered_origins_before_launch(self):
        self.store.save({"servers": ["http://example.invalid"]})
        with (
            patch("foundrycache.cli.health", return_value={"pid": 123}),
            patch("foundrycache.browser.executable", return_value="browser.exe"),
            patch("foundrycache.cli.subprocess.Popen") as launch,
        ):
            with self.assertRaisesRegex(ValueError, "Add the campaign"):
                main(
                    [
                        "--home",
                        str(self.store.root),
                        "browser",
                        "--launch",
                        "--url",
                        "http://other.invalid",
                    ]
                )
            launch.assert_not_called()

    def test_browser_url_and_profile_are_passed_without_a_shell(self):
        self.store.save({"servers": ["http://example.invalid"]})
        with (
            patch("foundrycache.cli.health", return_value={"pid": 123}),
            patch("foundrycache.browser.executable", return_value="browser.exe"),
            patch("foundrycache.cli.subprocess.Popen") as launch,
        ):
            main(
                [
                    "--home",
                    str(self.store.root),
                    "browser",
                    "--launch",
                    "--url",
                    "http://example.invalid",
                ]
            )
        args = launch.call_args.args[0]
        self.assertEqual(args[-1], "http://example.invalid:80")
        self.assertIn("--proxy-pac-url=http://127.0.0.1:8089/proxy.pac", args)
        self.assertNotIn("shell", launch.call_args.kwargs)
