from __future__ import annotations


class Crate:
    def __init__(self, size: int) -> None:
        self.size = size

    @property
    def extent(self) -> int:
        return self.size * 2
