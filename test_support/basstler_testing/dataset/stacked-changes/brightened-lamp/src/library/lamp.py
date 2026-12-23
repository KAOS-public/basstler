from __future__ import annotations


class Lamp:
    def light(self) -> None:
        self.is_lit = True

    def dim(self) -> None:
        self.is_lit = False

    def brighten(self) -> None:
        self.light()
