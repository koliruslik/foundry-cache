import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from foundrycache.native import MSI_SHA256, install_portable


class PortableInstallerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.package = self.root / "package.msi"
        self.package.write_bytes(b"synthetic MSI")
        self.addCleanup(patch.stopall)
        patch("foundrycache.native.os", SimpleNamespace(name="nt")).start()
        self.verify = patch("foundrycache.native.verify_digest").start()
        self.probe = patch(
            "foundrycache.native.subprocess.run",
            return_value=SimpleNamespace(
                returncode=0, stdout=b"Squid Cache: Version 7.8"
            ),
        ).start()

        def extract(source, destination):
            path = destination / "Squid/bin/squid.exe"
            path.parent.mkdir(parents=True)
            path.write_bytes(b"synthetic executable")

        self.extract = patch(
            "foundrycache.native.extract_msi", side_effect=extract
        ).start()

    def test_only_verified_generation_is_published(self):
        binary = install_portable(self.root, self.package)
        self.assertTrue(binary.exists())
        metadata = json.loads((self.root / "vendor/current.json").read_text())
        self.assertEqual(metadata["sha256"], MSI_SHA256)
        self.assertIn(metadata["directory"], binary.parts)
        self.verify.assert_called_once_with(self.package)
        self.assertEqual(self.probe.call_args.args[0][-1], "-v")

    def test_existing_verified_dependency_is_reused(self):
        first = install_portable(self.root, self.package)
        second = install_portable(self.root, self.package)
        self.assertEqual(first, second)
        self.assertEqual(self.extract.call_count, 1)

    def test_failed_probe_never_publishes_partial_installation(self):
        self.probe.return_value = SimpleNamespace(returncode=1, stdout=b"")
        with self.assertRaises(ValueError):
            install_portable(self.root, self.package)
        self.assertFalse((self.root / "vendor/current.json").exists())

    def test_bad_pointer_cannot_escape_vendor(self):
        (self.root / "vendor").mkdir()
        (self.root / "vendor/current.json").write_text(
            json.dumps({"directory": "../foreign", "sha256": MSI_SHA256})
        )
        with self.assertRaises(ValueError):
            install_portable(self.root, self.package)
        self.probe.assert_not_called()
        (self.root / "vendor/current.json").write_text(
            json.dumps({"directory": [], "sha256": MSI_SHA256})
        )
        with self.assertRaises(ValueError):
            install_portable(self.root, self.package)
