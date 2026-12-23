"""Numbered things of rooms that can be ended, kept in memory."""
from errors import Refused


class Register:
    def __init__(self, kind, unknown):
        """Keeps things of class `kind`; `unknown` refuses a missing number."""
        self._kind = kind
        self._unknown = unknown
        # By number; numbers only grow, so this is also the order of numbers.
        self._entries = {}
        self._last_number = 0

    def add(self, *fields):
        """Keeps a new entry and returns its number."""
        self._last_number += 1
        self._entries[self._last_number] = self._kind(
            self._last_number, *fields)
        return self._last_number

    def end(self, number):
        # The type check keeps lists and objects away from the dict lookup.
        if not isinstance(number, int) or number not in self._entries:
            raise Refused(self._unknown)
        del self._entries[number]

    def change_each(self, change):
        """Puts in place of each entry what `change` makes of it.

        `change` must keep the number.
        """
        self._entries = {n: change(e) for n, e in self._entries.items()}

    def end_in_room(self, room):
        for entry in self.in_room(room):
            self.end(entry.number)

    def entries(self):
        """All entries in the order of their numbers, as a copy."""
        return list(self._entries.values())

    def in_room(self, room):
        return [e for e in self._entries.values() if e.room == room]
