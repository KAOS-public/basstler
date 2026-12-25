from __future__ import annotations

from pathlib import Path

HERE = Path(__file__).parent


def files():
    return sorted(path.name for path in HERE.glob("*.txt"))


def lines_of(name):
    path = HERE / name
    return path.read_text(encoding="utf-8").splitlines() if path.exists() else []


def strict_lines_of(name):
    return (HERE / name).read_text(encoding="utf-8").splitlines()
