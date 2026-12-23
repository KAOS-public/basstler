"""What each user has been told about watched items, the last command first."""


class Inboxes:
    def __init__(self):
        self._notices = {}

    def deliver(self, written, watchers, by=None):
        """Tell the watchers about the journal entries of one command.

        `written` holds item number and field of each entry, for one item in
        the order of its journal. `watchers` maps item numbers to the users
        who watch the item. `by`, who gave the command, is told nothing.
        """
        new = {}
        for number, field in sorted(written, key=lambda entry: entry[0]):
            for user in watchers.get(number, set()) - {by}:
                new.setdefault(user, []).append((number, field))
        for user, notices in new.items():
            self._notices[user] = notices + self._notices.get(user, [])

    def forget(self, user):
        """Drop all notices of a user."""
        self._notices.pop(user, None)

    def notices(self, user):
        """The notices of a user."""
        return [
            {"item": number, "field": field}
            for number, field in self._notices.get(user, [])
        ]
