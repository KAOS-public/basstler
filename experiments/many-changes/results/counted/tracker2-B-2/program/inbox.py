"""The notices: one for each journal entry of a watched item."""


class Inbox:
    """Keeps the notices of each user, those of the last command first."""

    def __init__(self):
        self._notices = {}

    def deliver(self, written, watches, giver):
        """Notes what one command wrote into the journal.

        `written` maps item numbers to the new entries of that item,
        `watches` holds pairs of an item number and a user's name, and
        `giver`, who gave the command, is told nothing.
        """
        news = {}
        for number, user in sorted(watches):
            if user != giver:
                news.setdefault(user, []).extend(
                    {"item": number, "field": entry["field"]}
                    for entry in written.get(number, [])
                )
        for user, notices in news.items():
            self._notices[user] = notices + self.notices(user)

    def forget(self, user):
        """Drops all notices of the user."""
        self._notices.pop(user, None)

    def notices(self, user):
        return list(self._notices.get(user, []))
