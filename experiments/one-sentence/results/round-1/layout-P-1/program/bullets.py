"""Reads, numbers and prints the items of lists, bulleted or numbered."""

from typing import NamedTuple

from fill import hanging_lines

# The level of an item by the number of spaces before its marker.
LEVELS = {0: 1, 2: 2, 4: 3}
# What a line writes before an item: a bullet, or the sign to number it.
BULLET = "-"
NUMBERED = "+"


class Item(NamedTuple):
    level: int
    words: list
    # What is printed before the text. A numbered item has NUMBERED here until
    # it gets its number.
    marker: str = BULLET


class BulletList(NamedTuple):
    items: list


def read_item(line):
    """Return the item that the line starts, or None if it is ordinary text."""
    unindented = line.lstrip(" ")
    indentation = len(line) - len(unindented)
    markers = (BULLET, NUMBERED)
    if indentation not in LEVELS or not unindented.startswith(markers):
        return None
    marker, *words = unindented.split()
    if marker not in markers or not words:
        return None
    return Item(LEVELS[indentation], words, marker)


class Numbering:
    """Gives the numbered items of one list their numbers, from the top."""

    def __init__(self):
        self.restart()

    def restart(self):
        """Forget all numbers, as is due where a new list may start."""
        self.last_numbers = {}  # The last number of each level that counts.

    def number(self, item):
        """Return the next item of the list as it is to be printed."""
        # Any item ends the counting of the levels below its own.
        self.last_numbers = {level: last
                             for level, last in self.last_numbers.items()
                             if level <= item.level}
        if item.marker != NUMBERED:
            return item
        number = self.last_numbers.get(item.level, 0) + 1
        self.last_numbers[item.level] = number
        return item._replace(marker=f"{number}.")


def list_lines(bullet_list, width):
    """Return the printed lines of the list."""
    return [line
            for item in bullet_list.items
            for line in item_lines(item, width)]


def item_start(item):
    """Return what is printed before the first word of the item."""
    return "  " * (item.level - 1) + item.marker + " "


def text_room(item, width):
    """Return how many characters of the width are left for the item's text."""
    return width - len(item_start(item))


def item_lines(item, width):
    """Return the printed lines of the item."""
    return hanging_lines(item_start(item), item.words, width)
