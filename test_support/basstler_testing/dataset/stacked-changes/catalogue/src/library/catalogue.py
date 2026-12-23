from __future__ import annotations


class Listing:
    def find(self, *, title: str) -> str:
        return title


class Catalogue(Listing):
    pass
