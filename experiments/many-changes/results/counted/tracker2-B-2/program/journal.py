"""What happened to the items: one entry for every change of a shown field."""


class Journal:
    """Keeps the entries of each item, those of the last command first."""

    def __init__(self):
        self._entries = {}

    def record(self, before, after, by):
        """Notes what one command changed.

        `before` and `after` map item numbers to what `show` gave before and
        after that command, `by` names the user who gave it, or is None.
        An item that is only in `after` is new. Returns the new entries,
        by item number.
        """
        written = {}
        for number, old in before.items():
            written[number] = _changes(old, after[number], by)
            self._entries[number] = written[number] + self.entries(number)
        return written

    def entries(self, number):
        return list(self._entries.get(number, []))


def _changes(old, new, by):
    """The entries for one item, in the alphabetical order of the fields."""
    return [
        {"field": name, "from": old[name], "to": new[name], "by": by}
        for name in sorted(new)
        if old[name] != new[name]
    ]
