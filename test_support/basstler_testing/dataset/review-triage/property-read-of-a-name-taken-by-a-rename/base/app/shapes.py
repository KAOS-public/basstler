from __future__ import annotations


class Square:
    def __init__(self, size: int) -> None:
        self.size = size

    @property
    def extent(self) -> int:
        return self.size
