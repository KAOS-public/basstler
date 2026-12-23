"""What has happened to the fields of each item, kept in memory.

Each entry is also a notice to those who watched the item when it was written.
"""
import copy


def changes(before, after):
    """One entry for each field whose value differs, by field name."""
    return [
        {"field": name, "from": before.get(name), "to": after.get(name)}
        for name in sorted(before.keys() | after.keys())
        if before.get(name) != after.get(name)
    ]


class Journal:
    def __init__(self):
        # Item number to its entries, those of the last command first.
        self._entries = {}
        # User name to their notices, those of the last command first.
        self._notices = {}

    def record(self, before, after, by, watchers):
        """Note what one command did, given the items before and after it.

        `by` is the user who gave the command, or None. `watchers` maps item
        numbers to the names of the users watching them.

        Both map item numbers to what `show` gives. An item that is only
        in `after` was just created, which writes nothing.
        """
        written = {}
        for number in sorted(before):
            written[number] = [
                {**change, "by": by}
                for change in changes(before[number], after[number])]
            self._entries[number] = (
                written[number] + self._entries.get(number, []))
        self._notify(written, watchers, by)

    def _notify(self, written, watchers, by):
        """Give notice of the entries of one command, in the order given."""
        new = {}
        for number, entries in written.items():
            # Nobody is told of what they did themselves.
            for user in watchers.get(number, set()) - {by}:
                new.setdefault(user, []).extend(
                    {"item": number, "field": entry["field"]}
                    for entry in entries)
        for user, notices in new.items():
            self._notices[user] = notices + self._notices.get(user, [])

    def forget(self, user):
        """Drop the notices of a user."""
        self._notices.pop(user, None)

    def entries(self, number):
        return copy.deepcopy(self._entries.get(number, []))

    def notices(self, user):
        return copy.deepcopy(self._notices.get(user, []))
