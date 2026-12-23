"""What has happened to each item, and who was told about it.

The journal does not ask commands what they change: it compares what `show`
gives for every item before and after a command. So a new command or a new
field of an item needs nothing here. Every entry written is also a notice to
those who watch the item then.
"""
from collections import defaultdict
from contextlib import contextmanager


class Journal:
    def __init__(self):
        self._entries = defaultdict(list)  # item number to entries, newest first
        self._notices = defaultdict(list)  # user name to notices, newest first

    @contextmanager
    def recording(self, items, by, watchers_of):
        """Writes down how the one command run inside changes these items.

        `by` is who gave the command, or None; each entry names it.
        `watchers_of` gives for an item number the names of those watching;
        each of them but `by` gets a notice of each entry. The items must be
        in the order of their numbers, which the notices then keep.

        Nothing is written if the command raises.
        """
        before = [(item, item.shown()) for item in items]
        yield
        written = [
            (item.item, _changes(old, item.shown(), by))
            for item, old in before
        ]
        for number, changes in written:
            self._entries[number][:0] = changes
        self._notify(written, by, watchers_of)

    def _notify(self, written, by, watchers_of):
        """Puts the notices of one command before those of earlier ones."""
        new = defaultdict(list)
        for number, changes in written:
            for name in watchers_of(number) - {by}:
                new[name] += [
                    {"item": number, "field": change["field"]}
                    for change in changes
                ]
        for name, notices in new.items():
            self._notices[name][:0] = notices

    def entries(self, number):
        """The entries of an item: those of the last command come first."""
        return list(self._entries.get(number, []))

    def forget_notices(self, name):
        """Empties the inbox of a user who is removed."""
        self._notices.pop(name, None)

    def notices(self, name):
        """The notices of a user: those of the last command come first."""
        return list(self._notices.get(name, []))


def _changes(old, new, by):
    """One entry per field with another value, in the order of the names."""
    return [
        {"field": name, "from": old[name], "to": new[name], "by": by}
        for name in sorted(new)
        if old[name] != new[name]
    ]
