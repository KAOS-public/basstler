from __future__ import annotations

from pathlib import Path


def first_lines(directory: Path, names: set[str]) -> list[str]:
    return [(directory / name).read_text().splitlines()[0] for name in sorted(names)]
