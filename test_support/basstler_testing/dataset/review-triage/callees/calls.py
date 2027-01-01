"""
Calls reaching their callee in every way a call can.
"""

from __future__ import annotations


def sort(count):
    return count


class Furniture:
    def sort(self, count):
        return count


class Book:
    def open(self, page):
        return page


class Shelf(Furniture):
    def fill(self: Shelf, book: Book, box) -> None:
        self.sort(2)
        super().sort(3)
        self.label.print(4)
        book.open(5)
        box.open(6)
        sort(7)
        (box or book)(8)

    @classmethod
    def of_size(cls):
        return cls(1)
