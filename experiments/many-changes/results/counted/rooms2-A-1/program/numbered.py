"""Entries of rooms, each under its own number: 1, 2, 3, ..."""

from errors import Refused
from values import is_whole_number


class NumberedList:
    def __init__(self, entry_type, unknown_error):
        """A list of `entry_type`, which has to have a `room`."""
        self._entry_type = entry_type
        self._unknown_error = unknown_error
        self._entries = {}  # number -> entry, in order of numbers
        self._last_number = 0

    def add(self, **fields):
        """Make an entry of the fields and return its number."""
        self._last_number += 1
        self._entries[self._last_number] = self._entry_type(**fields)
        return self._last_number

    def remove(self, number):
        # As for bookings, only a whole number can name an entry.
        if not is_whole_number(number) or number not in self._entries:
            raise Refused(self._unknown_error)
        del self._entries[number]

    def remove_room(self, room):
        """Remove all entries of that room; their numbers are not used again."""
        for number, _ in self.in_room(room):
            del self._entries[number]

    def in_room(self, room):
        """The numbers and entries of that room, in order of the numbers."""
        return [(number, entry)
                for number, entry in self._entries.items()
                if entry.room == room]

    def items(self):
        """All numbers and entries, safe to remove entries while going over."""
        return list(self._entries.items())
