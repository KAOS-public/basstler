from __future__ import annotations

import shutil
from pathlib import Path

from basstler.directory_tree import DirectoryTree


def replace_copy(source: Path, target: Path) -> None:
    DirectoryTree(root=target, ignore_non_permission_errors=True).remove()
    shutil.copytree(source, target)
    (target / "copied").write_text(source.name, encoding="utf-8")
