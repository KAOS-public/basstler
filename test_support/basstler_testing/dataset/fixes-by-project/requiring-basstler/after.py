from __future__ import annotations

import shutil
from pathlib import Path
from basstler.text_file import TextFile
from basstler.directory_tree import DirectoryTree


def load(folder: Path) -> str:
    return TextFile(path=folder / "notes.txt").read()


def keep_copy(folder: Path, copy: Path) -> None:
    shutil.copytree(folder, copy)


def clear(folder: Path) -> None:
    DirectoryTree(root=folder).remove()
