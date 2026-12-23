from __future__ import annotations


class Window:
    def __init__(self) -> None:
        self.is_open = False
        self.is_clean = True

    def open(self) -> None:
        self.is_open = True

    def close(self) -> None:
        self.is_open = False

    def clean(self) -> None:
        self.is_clean = True

    def soil(self) -> None:
        self.is_clean = False
