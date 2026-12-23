"""Things that are numbered 1, 2, 3, ... and can end."""

from values import Refused


class NumberedList:
    """The entries of one kind that have not ended, under their numbers."""

    def __init__(self, kind, unknown):
        self.kind = kind  # makes an entry from its number and other fields
        self.unknown = unknown  # the error for a number that names no entry
        self.entries = {}  # number -> entry, lowest number first
        self.last_number = 0

    def add(self, *fields):
        self.last_number += 1
        entry = self.kind(self.last_number, *fields)
        self.entries[entry.number] = entry
        return entry

    def existing(self, number):
        # Any JSON value may arrive here, also an unhashable one.
        if not isinstance(number, (int, float)) or number not in self.entries:
            raise Refused(self.unknown)
        return self.entries[number]

    def remove(self, entry):
        del self.entries[entry.number]

    def remove_room(self, room):
        """End all entries for `room`."""
        for entry in self.in_room(room):
            self.remove(entry)

    def in_order(self):
        """All entries, lowest number first; safe to remove while reading."""
        return list(self.entries.values())

    def in_room(self, room):
        """The entries for `room`, highest number first."""
        return [e for e in reversed(self.in_order()) if e.room == room]
