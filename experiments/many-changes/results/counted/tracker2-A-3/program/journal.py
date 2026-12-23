"""What has changed in each item, one entry for each field and command."""


def changes(before, after, by):
    """The entries for the fields that differ, in the order of their names."""
    return [
        {"field": name, "from": before[name], "to": after[name], "by": by}
        for name in sorted(before)
        if before[name] != after[name]
    ]


class Journal:
    def __init__(self):
        self._entries = {}

    def record(self, before, after, by=None):
        """Notes what one command did.

        `before` and `after` map item numbers to the fields of the item. An
        item that is not in `before` was just created and gets no entry.
        `by` names who gave the command, or is None. Returns the new entries
        by item number.
        """
        written = {number: changes(fields, after[number], by)
                   for number, fields in before.items()}
        for number, latest in written.items():
            self._entries[number] = latest + self.entries(number)
        return written

    def entries(self, number):
        """The entries of one item, those of the last command first."""
        return list(self._entries.get(number, []))
