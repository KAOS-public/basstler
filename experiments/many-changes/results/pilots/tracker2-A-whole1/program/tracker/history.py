"""The journals of the items and the inboxes of the users.

Both only grow once a command has been accepted, so copies of the store share
them. Each command adds one batch; reading gives the newest batch first.
"""
from collections import defaultdict


def newest_first(batches):
    return [entry for batch in reversed(batches) for entry in batch]


def changes(before, after):
    """(item number, field, old, new), by item number and then field name."""
    for number in sorted(before.items):
        old = before.items[number].shown()
        new = after.items[number].shown()
        for name in sorted(old):
            if old[name] != new[name]:
                yield number, name, old[name], new[name]


class History:
    def __init__(self):
        self._journals = defaultdict(list)
        self._inboxes = defaultdict(list)

    def __deepcopy__(self, memo):
        return self

    def journal(self, number):
        return newest_first(self._journals.get(number, []))

    def inbox(self, user):
        return newest_first(self._inboxes.get(user, []))

    def record(self, before, after, by):
        """Writes down what one whole command changed."""
        changed = list(changes(before, after))
        self._write_journals(changed, by)
        self._write_inboxes(changed, after.users, by)
        for name in before.users.keys() - after.users.keys():
            self._inboxes.pop(name, None)

    def _write_journals(self, changed, by):
        batches = defaultdict(list)
        for number, name, old, new in changed:
            batches[number].append(
                {"field": name, "from": old, "to": new, "by": by})
        for number, batch in batches.items():
            self._journals[number].append(batch)

    def _write_inboxes(self, changed, users, by):
        for user_name, user in users.items():
            batch = [{"item": number, "field": name}
                     for number, name, _, _ in changed
                     if number in user.watching and user_name != by]
            if batch:
                self._inboxes[user_name].append(batch)
