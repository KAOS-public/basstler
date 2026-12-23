"""Who watches which item, and what they have been told about it."""


class Watching:
    def __init__(self):
        self._watched = set()  # pairs of user and item number
        self._inboxes = {}  # the notices of each user
        self._pending = []  # pairs of user and notice, of the running command

    def watch(self, user, number):
        self._watched.add((user, number))

    def unwatch(self, user, number):
        self._watched.discard((user, number))

    def forget(self, user):
        """Drops what the user watches and what they have been told."""
        self._watched = {pair for pair in self._watched if pair[0] != user}
        self._inboxes.pop(user, None)

    def note(self, written):
        """Prepares notices about new journal entries.

        `written` maps item numbers to their new entries. Whoever watches an
        item hears of each of its entries, unless they are its `by`. A command
        made of several calls this once for each, in the order it runs them.
        """
        latest = [
            (user, {"item": number, "field": entry["field"]})
            for number, entries in written.items()
            for entry in entries
            for user in self._watchers(number)
            if user != entry["by"]
        ]
        self._pending = latest + self._pending

    def deliver(self):
        """Puts what the command did on top of the inboxes, by item number."""
        ordered = sorted(self._pending, key=lambda pair: pair[1]["item"])
        latest = {}
        for user, notice in ordered:
            latest.setdefault(user, []).append(notice)
        for user, notices in latest.items():
            self._inboxes[user] = notices + self.notices(user)
        self._pending = []

    def notices(self, user):
        """The notices for the user, those of the last command first."""
        return list(self._inboxes.get(user, []))

    def _watchers(self, number):
        return [user for user, watched in self._watched if watched == number]
