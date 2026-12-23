"""Things that belong to a room and are numbered 1, 2, 3, ... until they end."""
from values import Refused, is_whole


class Numbered:
    """The entries of one kind; each has a `room` and a `listed` method."""

    def __init__(self, unknown):
        self._unknown = unknown  # the error code for a number without entry
        self._entries = {}  # number -> entry, in the order of the numbers
        self._last_number = 0

    def add(self, make):
        """Keep the entry that `make` builds from its number; return that."""
        self._last_number += 1
        self._entries[self._last_number] = make(self._last_number)
        return self._last_number

    def end(self, number):
        if not is_whole(number) or number not in self._entries:
            raise Refused(self._unknown)
        del self._entries[number]

    def end_room(self, room):
        """End all entries of the room."""
        self._entries = {number: entry
                         for number, entry in self._entries.items()
                         if entry.room != room}

    def items(self):
        """Return (number, entry) of all, the lowest number first."""
        return list(self._entries.items())

    def of_room(self, room):
        """Return the entries of the room, the lowest number first."""
        return [entry for entry in self._entries.values() if entry.room == room]

    def listed_for(self, room):
        """Return the list of the room as answered, the highest number first."""
        return [entry.listed() for entry in reversed(self.of_room(room))]
