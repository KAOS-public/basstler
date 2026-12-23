"""What has happened to the fields of the items, and who is told of it."""


def changes(before, after, by):
    """One entry for each field with another value, by the field names."""
    return [{"field": name, "from": before[name], "to": after[name], "by": by}
            for name in sorted(after) if before[name] != after[name]]


class Journal:
    """The entries of every item and the notices of every user.

    In both, those of the last command come first. The notices of one command
    stand in the order of the item numbers.
    """

    def __init__(self):
        self._entries = {}
        self._notices = {}  # by the name of the user

    def record(self, before, after, by, watchers):
        """Note what one command did.

        `before` and `after` map item numbers to the fields of the item. An
        item that the command has created is not in `before`. `by` names the
        user who gave the command, or is None. `watchers` maps item numbers
        to the names of the users watching the item.
        """
        notices = {}  # those of this command, by the name of the user
        for number in sorted(before):
            entries = changes(before[number], after[number], by)
            self._entries[number] = entries + self.entries(number)
            for user in watchers.get(number, set()) - {by}:
                notices.setdefault(user, []).extend(
                    {"item": number, "field": entry["field"]}
                    for entry in entries)
        for user, new in notices.items():
            self._notices[user] = new + self.notices(user)

    def forget(self, user):
        """Drop the notices of a user."""
        self._notices.pop(user, None)

    def entries(self, number):
        return self._entries.get(number, [])

    def notices(self, user):
        return self._notices.get(user, [])
