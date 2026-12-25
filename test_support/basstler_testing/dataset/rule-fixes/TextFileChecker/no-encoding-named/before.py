from __future__ import annotations
from pathlib import Path


def load(page: Path) -> str:
    return page.read_text(encoding=None)
