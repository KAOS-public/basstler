from __future__ import annotations

from library.shelf import Shelf


def open_door(shelf: Shelf) -> None:
    shelf.add(book="a guide")
