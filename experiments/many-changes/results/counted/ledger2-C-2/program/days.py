"""The days of the bank, and how much money may leave each account in one of them."""

from collections import Counter

from refusal import Refused


class Days:
    """The number of the present day, the daily limits, and what has left each account today."""

    def __init__(self):
        self.today = 1
        self._limits = {}
        self._left_today = Counter()

    def go_on(self):
        """Go to the next day and return its number."""
        self.today += 1
        self._left_today.clear()
        return self.today

    def set_limit(self, name, limit):
        """Set the daily limit, None for no limit, and return the one that was valid until now."""
        before = self._limits.get(name)
        self._limits[name] = limit
        return before

    def rename(self, name, new):
        """Move the daily limit and what has left today to the new name of the account."""
        self._limits[new] = self._limits.pop(name, None)
        self._left_today[new] = self._left_today.pop(name, 0)

    def count(self, name, amount):
        """Note that money has left the account, whether it has a limit or not."""
        self._left_today[name] += amount

    def require_within_limit(self, name, amount):
        limit = self._limits.get(name)
        if limit is not None and self._left_today[name] + amount > limit:
            raise Refused("over_daily_limit")
