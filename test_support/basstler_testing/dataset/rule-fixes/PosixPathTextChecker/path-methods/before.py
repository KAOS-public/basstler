"""
Writes the paths that the methods of a path give, and those of no other path, as text.
"""

from __future__ import annotations

import pathlib
from pathlib import Path


def texts(name: str) -> list[str]:
    """
    :return: The text of each path.
    """
    return [
        str(Path(name).absolute()),
        str(Path(name).expanduser()),
        str(Path(name).joinpath("page.html")),
        str(Path(name).readlink()),
        str(Path(name).rename("page.html")),
        str(Path(name).replace("page.html")),
        str(Path(name).with_segments("page.html")),
        str(Path(name).with_stem("page")),
        str(Path.cwd()),
        str(pathlib.Path.home()),
    ]
