from __future__ import annotations

from library.catalogue import Catalogue


def borrow(title: str) -> str:
    return Catalogue().find(title=title)
