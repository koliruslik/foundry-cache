"""Foundry Cache CLI entry point and compatibility exports."""

from foundrycache.cli import entrypoint, main
from foundrycache.config import DEFAULT, origin
from foundrycache.generation import render
from foundrycache.storage import Store, atomic

__all__ = ["main", "DEFAULT", "origin", "render", "Store", "atomic"]

if __name__ == "__main__":
    raise SystemExit(entrypoint())
