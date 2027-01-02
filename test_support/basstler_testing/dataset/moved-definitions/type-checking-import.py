from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path


def name_folder(folder: Path) -> str:
    return "folder"
