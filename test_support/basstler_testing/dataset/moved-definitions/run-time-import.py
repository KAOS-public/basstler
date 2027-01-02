from __future__ import annotations

from pathlib import Path


def find_home() -> str:
    return Path("home").name
