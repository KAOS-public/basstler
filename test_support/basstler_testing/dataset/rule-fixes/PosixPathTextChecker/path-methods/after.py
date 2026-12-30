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
        Path(name).absolute().as_posix(),
        Path(name).expanduser().as_posix(),
        Path(name).joinpath("page.html").as_posix(),
        Path(name).readlink().as_posix(),
        Path(name).rename("page.html").as_posix(),
        Path(name).replace("page.html").as_posix(),
        Path(name).with_segments("page.html").as_posix(),
        Path(name).with_stem("page").as_posix(),
        Path.cwd().as_posix(),
        pathlib.Path.home().as_posix(),
    ]
