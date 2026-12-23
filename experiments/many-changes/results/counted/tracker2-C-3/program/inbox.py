"""What each user is told: one notice for every journal entry of an item that the user was watching, latest first."""


class Inbox:
    def __init__(self):
        self._notices = {}

    def deliver(self, written, watching, author):
        """Note what one command wrote into the journal.

        `written` holds (item number, entries) in the order of the numbers, `watching` the pairs of item number and
        user, `author` who gave the command (None for nobody), who is told nothing.
        """
        new = {}
        for number, entries in written:
            for user in (user for item, user in watching if item == number and user != author):
                new.setdefault(user, []).extend({"item": number, "field": entry["field"]} for entry in entries)
        for user, notices in new.items():
            # Put in front as one block, as the journal does with the entries of a command.
            self._notices.setdefault(user, [])[:0] = notices

    def forget(self, user):
        """Drop all notices of the user."""
        self._notices.pop(user, None)

    def notices(self, user):
        return [dict(notice) for notice in self._notices.get(user, [])]
