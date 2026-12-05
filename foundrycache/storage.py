"""Immutable generations and a single atomic configuration commit point."""

from contextlib import contextmanager
import copy
import json
import os
from pathlib import Path
import shutil
import uuid

from .config import DEFAULT, validate
from .generation import compose_text, render


def atomic(path, content):
    """Write and flush a sibling temporary file before an atomic replace."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        with temp.open("w", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


class Store:
    """Persist an installation without changing another installation's state."""

    def __init__(self, root):
        self.root = Path(root).resolve()

    def state(self):
        path = self.root / "current.json"
        if not path.exists():
            legacy = self.root / "config.json"
            config = (
                json.loads(legacy.read_text(encoding="utf-8"))
                if legacy.exists()
                else copy.deepcopy(DEFAULT)
            )
            return {"generation": None, "config": validate(config)}
        state = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(state, dict) or "config" not in state:
            raise ValueError("Invalid configuration pointer.")
        generation = state.get("generation", "")
        if (
            not isinstance(generation, str)
            or len(generation) != 32
            or any(x not in "0123456789abcdef" for x in generation)
        ):
            raise ValueError("Invalid configuration generation.")
        state["config"] = validate(state["config"])
        if not (self.root / "generations" / generation / "squid.conf").is_file():
            raise ValueError(
                "Configuration generation is missing; restore a verified backup."
            )
        return state

    def load(self):
        return self.state()["config"]

    def generation(self):
        state = self.state()
        if state["generation"] is None:
            raise ValueError(
                "No generated installation configuration. Run install or add first."
            )
        return self.root / "generations" / state["generation"]

    @contextmanager
    def lock(self, name=".lock"):
        self.root.mkdir(parents=True, exist_ok=True)
        with (self.root / name).open("a+b") as stream:
            stream.seek(0)
            if os.name == "nt":
                import msvcrt

                stream.seek(0, os.SEEK_END)
                if stream.tell() == 0:
                    stream.write(b"0")
                    stream.flush()
                stream.seek(0)
                try:
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                except OSError:
                    raise ValueError(
                        "Another command is updating this installation."
                    ) from None
            else:
                import fcntl

                try:
                    fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError:
                    raise ValueError(
                        "Another command is updating this installation."
                    ) from None
            try:
                yield
            finally:
                if os.name == "nt":
                    stream.seek(0)
                    msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(stream.fileno(), fcntl.LOCK_UN)

    def save(self, config, validator=None, expected=None):
        c = validate(config)
        with self.lock():
            if expected is not None and self.state() != expected:
                raise ValueError(
                    "Configuration changed concurrently. Retry the command."
                )
            ident = uuid.uuid4().hex
            folder = self.root / "generations" / ident
            folder.mkdir(parents=True)
            try:
                squid, pac = render(c, self.root)
                atomic(folder / "squid.conf", squid)
                atomic(folder / "proxy.pac", pac)
                atomic(folder / "compose.yml", compose_text(c, folder))
                if validator:
                    validator(c, folder)
                atomic(
                    self.root / "current.json",
                    json.dumps({"generation": ident, "config": c}, indent=2) + "\n",
                )
            except BaseException:
                shutil.rmtree(folder)
                raise
        return c
