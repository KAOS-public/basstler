"""Who watches which item, and the notices each user has got."""

from collections import defaultdict


class Watching:
    def __init__(self):
        self._watchers = defaultdict(set)  # the users watching each item
        self._notices = defaultdict(list)  # the notices of each user

    def start(self, number, user):
        self._watchers[number].add(user)

    def stop(self, number, user):
        self._watchers[number].discard(user)

    def forget(self, user):
        """Drop what the user watches and the notices the user has got."""
        for watchers in self._watchers.values():
            watchers.discard(user)
        self._notices.pop(user, None)

    def notify(self, written, by):
        """Tell the watchers, but not `by`, what one command wrote.

        `written` has the item number and field of each journal entry of the command, in the order of the notices.
        """
        new = defaultdict(list)
        for number, field in written:
            for user in self._watchers.get(number, set()) - {by}:
                new[user].append({"item": number, "field": field})
        for user, notices in new.items():
            self._notices[user][:0] = notices  # the last command comes first

    def notices(self, user):
        return list(self._notices.get(user, []))
