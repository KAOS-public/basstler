from __future__ import annotations

from app.boxes import Crate


def total(crate: Crate) -> int:
    return crate.extent()
