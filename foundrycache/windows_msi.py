"""Extract MSI data without executing installer actions or registering services."""

import ctypes
from ctypes import wintypes
from pathlib import Path
import subprocess
import tempfile


def extract_msi(source, destination):
    """Read embedded cabinets and File/Directory tables through Windows Installer."""
    api = ctypes.WinDLL("msi")
    handle = wintypes.UINT
    for name, args in {
        "MsiOpenDatabaseW": [
            wintypes.LPCWSTR,
            wintypes.LPCWSTR,
            ctypes.POINTER(handle),
        ],
        "MsiDatabaseOpenViewW": [handle, wintypes.LPCWSTR, ctypes.POINTER(handle)],
        "MsiViewExecute": [handle, handle],
        "MsiViewFetch": [handle, ctypes.POINTER(handle)],
        "MsiRecordGetStringW": [
            handle,
            wintypes.UINT,
            wintypes.LPWSTR,
            ctypes.POINTER(wintypes.DWORD),
        ],
        "MsiRecordReadStream": [
            handle,
            wintypes.UINT,
            ctypes.c_void_p,
            ctypes.POINTER(wintypes.DWORD),
        ],
        "MsiCloseHandle": [handle],
    }.items():
        getattr(api, name).argtypes = args
        getattr(api, name).restype = wintypes.UINT

    def check(code):
        if code:
            raise OSError(f"Windows Installer data read failed ({code}).")

    def string(record, column):
        length = wintypes.DWORD(0)
        code = api.MsiRecordGetStringW(record, column, None, ctypes.byref(length))
        if code not in (0, 234):
            check(code)
        length.value += 1
        buffer = ctypes.create_unicode_buffer(length.value)
        check(api.MsiRecordGetStringW(record, column, buffer, ctypes.byref(length)))
        return buffer.value

    database = handle()
    check(
        api.MsiOpenDatabaseW(str(Path(source).resolve()), None, ctypes.byref(database))
    )
    destination = Path(destination).resolve()
    destination.mkdir(parents=True, exist_ok=True)

    def rows(sql, count):
        view = handle()
        check(api.MsiDatabaseOpenViewW(database, sql, ctypes.byref(view)))
        try:
            check(api.MsiViewExecute(view, 0))
            while True:
                record = handle()
                code = api.MsiViewFetch(view, ctypes.byref(record))
                if code == 259:
                    break
                check(code)
                try:
                    yield record, [string(record, i) for i in range(1, count + 1)]
                finally:
                    api.MsiCloseHandle(record)
        finally:
            api.MsiCloseHandle(view)

    def safe_segment(text):
        text = text.split("|")[-1]
        if text in ("", "."):
            return ""
        if text == ".." or any(c in text for c in "/\\:\n\r"):
            raise ValueError("Unsafe MSI file path.")
        return text

    try:
        directories = {
            r[0]: (r[1], r[2])
            for _, r in rows(
                "SELECT `Directory`, `Directory_Parent`, `DefaultDir` FROM `Directory`",
                3,
            )
        }
        components = {
            r[0]: r[1]
            for _, r in rows("SELECT `Component`, `Directory_` FROM `Component`", 2)
        }

        def directory(key, visited=None):
            visited = set() if visited is None else visited
            if key in visited:
                raise ValueError("Cyclic MSI directory table.")
            visited.add(key)
            parent, name = directories[key]
            if not parent:
                return destination
            return directory(parent, visited) / safe_segment(name.split(":")[0])

        with tempfile.TemporaryDirectory(dir=destination) as scratch:
            scratch = Path(scratch)
            cabinets = [r[0] for _, r in rows("SELECT `Cabinet` FROM `Media`", 1)]
            for index, cabinet in enumerate(cabinets):
                if not cabinet.startswith("#") or "'" in cabinet:
                    raise ValueError("Only embedded MSI cabinets are supported.")
                cab = scratch / f"data-{index}.cab"
                for record, _ in rows(
                    "SELECT `Data` FROM `_Streams` WHERE `Name`='" + cabinet[1:] + "'",
                    0,
                ):
                    with cab.open("wb") as stream:
                        while True:
                            buffer = ctypes.create_string_buffer(65536)
                            length = wintypes.DWORD(len(buffer))
                            check(
                                api.MsiRecordReadStream(
                                    record, 1, buffer, ctypes.byref(length)
                                )
                            )
                            if length.value == 0:
                                break
                            stream.write(buffer.raw[: length.value])
                subprocess.run(
                    ["expand.exe", str(cab), "-F:*", str(scratch)],
                    check=True,
                    capture_output=True,
                )
                cab.unlink()
            for _, row in rows(
                "SELECT `File`, `FileName`, `Component_` FROM `File`", 3
            ):
                file_id, filename, component = row
                src = scratch / safe_segment(file_id)
                dest = directory(components[component]) / safe_segment(filename)
                if not dest.resolve().is_relative_to(destination) or not src.is_file():
                    raise ValueError("Missing or unsafe MSI payload.")
                dest.parent.mkdir(parents=True, exist_ok=True)
                src.replace(dest)
    finally:
        api.MsiCloseHandle(database)
