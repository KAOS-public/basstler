from __future__ import annotations
from pathlib import Path
from basstler.text_file import TextFile


def load(page: Path) -> str:
    return TextFile(path=page).read()
