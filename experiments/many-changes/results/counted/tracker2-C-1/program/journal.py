"""What commands did to the fields of items: the form of the entries and their order."""

from collections import defaultdict


def changes(before, after, by):
    """One entry for each field whose value differs, in the alphabetical order of the field names."""
    return [{"field": field, "from": before.get(field), "to": after[field], "by": by}
            for field in sorted(after) if before.get(field) != after[field]]


class Journal:
    def __init__(self):
        self._entries = defaultdict(list)

    def record(self, before, after, by=None):
        """Add what one command did; `before` and `after` map item numbers to all their shown fields.

        Answers with the item number and field of each new entry, in the order of `before` and then of the fields.
        """
        written = []
        for number, old in before.items():
            new = changes(old, after[number], by)
            self._entries[number][:0] = new  # the last command comes first
            written += [(number, entry["field"]) for entry in new]
        return written

    def entries(self, number):
        return list(self._entries.get(number, []))
