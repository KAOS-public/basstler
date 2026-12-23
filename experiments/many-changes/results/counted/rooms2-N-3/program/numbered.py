"""Entries that are numbered 1, 2, 3, ..., belong to a room and can end."""

from errors import Refused


class NumberedList:
    """Keeps the entries that have not ended.

    An entry is anything with `number` and `room`. A number is never used again.
    """

    unknown_error: str
    """The error code for a number that no entry has; set by each subclass."""

    def __init__(self):
        self._entries = {}  # number -> entry, in the order of the numbers
        self._last_number = 0

    def _add_numbered(self, entry_type, *values):
        """Add `entry_type(number, *values)` and return it."""
        self._last_number += 1
        entry = entry_type(self._last_number, *values)
        self._entries[entry.number] = entry
        return entry

    def remove(self, number):
        """End an entry."""
        # The type check keeps 1.0 from standing for entry 1.
        if type(number) is not int or number not in self._entries:
            raise Refused(self.unknown_error)
        del self._entries[number]

    def remove_all_in(self, room):
        """End all entries of the room."""
        for entry in self.in_room(room):
            del self._entries[entry.number]

    def in_room(self, room):
        """Return the room's entries, in the order of the numbers."""
        return [e for e in self._entries.values() if e.room == room]
