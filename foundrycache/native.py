"""Verified portable Windows dependency installation without MSI side effects."""

import hashlib
import os
import json
import re
import uuid
from pathlib import Path
import shutil
import subprocess
import tempfile
import urllib.request

from .windows_msi import extract_msi
from .storage import atomic

MSI_URL = "https://www.diladele.com/pkg/squid/7.8/squid-7.8_amd64.msi"
MSI_SHA256 = "a2ba4fde87e7deacab84c13fab20dcc1fb0e226b72fee81612f7cb66022d8cc3"


def verify_digest(path, expected=MSI_SHA256):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest() != expected:
        raise ValueError("Squid MSI integrity check failed. Nothing was installed.")


def install_portable(root, msi=None):
    """Extract the pinned MSI; never execute MSI custom actions or register a service."""
    if os.name != "nt":
        raise ValueError(
            "Automatic native dependency installation is supported on Windows only. Use --squid-bin on other platforms."
        )
    root = Path(root)
    vendor = root / "vendor"
    vendor.mkdir(parents=True, exist_ok=True)
    pointer = vendor / "current.json"
    if pointer.exists():
        installed = json.loads(pointer.read_text())
        if (
            not isinstance(installed, dict)
            or not isinstance(installed.get("directory"), str)
            or not re.fullmatch(
                r"squid-7[.]8-[0-9a-f]{32}", installed.get("directory", "")
            )
            or installed.get("sha256") != MSI_SHA256
        ):
            raise ValueError("Invalid portable dependency pointer.")
        executable = vendor / installed["directory"] / "Squid" / "bin" / "squid.exe"
        if not executable.is_file():
            raise ValueError(
                "Portable dependency is incomplete; retain its files and select a verified binary."
            )
        verify = subprocess.run(
            [str(executable), "-v"], capture_output=True, timeout=20
        )
        if verify.returncode or b"Version 7.8" not in verify.stdout:
            raise ValueError("Existing portable Squid cannot start; run doctor.")
        return executable
    generation = vendor / ("squid-7.8-" + uuid.uuid4().hex)
    try:
        with tempfile.TemporaryDirectory(dir=vendor) as temp:
            package = Path(msi) if msi else Path(temp) / "squid.msi"
            if msi is None:
                opener = urllib.request.build_opener()
                with (
                    opener.open(MSI_URL, timeout=60) as source,
                    package.open("wb") as dest,
                ):
                    if source.url != MSI_URL:
                        raise ValueError("Unexpected installer redirect.")
                    shutil.copyfileobj(source, dest, 1024 * 1024)
            verify_digest(package)
            extract_msi(package, generation)
            (generation / "Squid" / "dev" / "shm").mkdir(parents=True, exist_ok=True)
            executable = generation / "Squid" / "bin" / "squid.exe"
            if not executable.is_file():
                raise ValueError("Squid payload is incomplete.")
            result = subprocess.run(
                [str(executable), "-v"], capture_output=True, timeout=30
            )
            if result.returncode or b"Version 7.8" not in result.stdout:
                raise ValueError("Extracted Squid failed its version check.")
            atomic(
                pointer,
                json.dumps({"directory": generation.name, "sha256": MSI_SHA256}) + "\n",
            )
        return executable
    except BaseException:
        if generation.exists():
            shutil.rmtree(generation, ignore_errors=True)
        raise
