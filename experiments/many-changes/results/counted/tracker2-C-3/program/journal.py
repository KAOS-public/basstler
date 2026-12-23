"""What has happened to each item: one entry for every field that a command changed, the latest command first."""


def changes(before, after):
    """One entry for every field whose value differs, in the alphabetical order of the field names."""
    return [{"field": name, "from": before.get(name), "to": after.get(name)}
            for name in sorted(before.keys() | after.keys()) if before.get(name) != after.get(name)]


class Journal:
    def __init__(self):
        self._entries = {}

    def record(self, before, after, user):
        """Note what one command did; both map item numbers to all their fields, before and after it.

        `user` is who gave the command, None for nobody. Answers what was written, as (item number, entries) in the
        order of the numbers.
        """
        written = []
        for number, fields in sorted(before.items()):
            # Put in front as one block: the latest command comes first, its own entries stay in order.
            entries = [{**change, "by": user} for change in changes(fields, after[number])]
            self._entries.setdefault(number, [])[:0] = entries
            written.append((number, entries))
        return written

    def entries(self, number):
        return [dict(entry) for entry in self._entries.get(number, [])]
