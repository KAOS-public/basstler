from __future__ import annotations

from library.shelf import Shelf


class Lamp:
    shelf: Shelf

    def light(self) -> None:
        self.is_lit = True
