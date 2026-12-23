"""What happened to the items: one entry for each changed field.

Each user also has notices of the entries written while they watched the item.

Every list of things that happened starts with what the last command did.
"""
import collections
import copy


def changes(before, after, by):
    """Return the entries that lead from one view of an item to another.

    They stand in the alphabetical order of the field names.
    `by` names the user who caused them, or is None.
    """
    return [{"field": field, "from": before.get(field), "to": after.get(field),
             "by": by}
            for field in sorted(before.keys() | after.keys())
            if before.get(field) != after.get(field)]


class Journal:
    def __init__(self):
        self._entries = {}
        self._notices = {}

    def record(self, before, after, by, watchers=None):
        """Note what one command, given by `by`, changed.

        `before` and `after` map item numbers to what `show` gives for them.
        Items that are not in `before` are new, and creating them writes
        nothing. `watchers` maps item numbers to the users watching them.
        """
        watchers = watchers or {}
        news = collections.defaultdict(list)
        for number, view in sorted(before.items()):
            written = changes(view, after[number], by)
            self._entries.setdefault(number, [])[:0] = written
            for user in watchers.get(number, set()) - {by}:
                news[user].extend({"item": number, "field": entry["field"]}
                                  for entry in written)
        for user, notices in news.items():
            self._notices.setdefault(user, [])[:0] = notices

    def drop_notices(self, user):
        self._notices.pop(user, None)

    def save_notices(self):
        """Return what `restore_notices` needs to undo `drop_notices`."""
        return dict(self._notices)

    def restore_notices(self, saved):
        self._notices = saved

    def entries(self, number):
        return copy.deepcopy(self._entries.get(number, []))

    def notices(self, user):
        return copy.deepcopy(self._notices.get(user, []))
