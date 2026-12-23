from __future__ import annotations

import shutil
from pathlib import Path


def load(folder: Path) -> str:
    return (folder / "notes.txt").read_text(encoding="utf-8")


def keep_copy(folder: Path, copy: Path) -> None:
    shutil.copytree(folder, copy)


def clear(folder: Path) -> None:
    shutil.rmtree(folder)
