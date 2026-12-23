"""What has changed in each item, the last command first."""


class Journal:
    def __init__(self):
        self._entries = {}

    def record(self, before, after, by=None):
        """Note what one command changed.

        Both arguments map item numbers to the fields of the item, as they
        were before and after the command. An item that is only in `after`
        was created by it and gets no entry. `by` is the user who gave the
        command, or None. Returns item number and field of each new entry.
        """
        written = []
        for number, fields in before.items():
            changes = _changes(fields, after[number], by)
            self._entries[number] = changes + self.entries(number)
            written += [(number, change["field"]) for change in changes]
        return written

    def entries(self, number):
        """The entries of an item."""
        return self._entries.get(number, [])


def _changes(before, after, by):
    """One entry for each field with a new value, in the order of the names."""
    return [
        {"field": name, "from": before.get(name), "to": after.get(name), "by": by}
        for name in sorted(before.keys() | after.keys())
        if before.get(name) != after.get(name)
    ]
