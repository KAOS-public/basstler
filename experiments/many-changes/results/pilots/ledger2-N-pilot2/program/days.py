"""The present day, the daily limits and what has left each account today."""

from errors import Refused
from renaming import move_key


class Days:
    """Counts the days, from 1. Fees are not to be counted here."""

    def __init__(self):
        self.today = 1
        self._limits = {}
        self._left_today = {}

    def next_day(self):
        """Go to the next day, on which nothing has left yet; return it."""
        self.today += 1
        self._left_today.clear()
        return self.today

    def require_begun(self, day):
        """Refuse unless `day`, any JSON value, is today or an earlier day."""
        # type() first: True is an int to Python, not to us.
        if type(day) is not int or not 1 <= day <= self.today:
            raise Refused("bad_day")

    def set_limit(self, account, limit):
        """Set the daily limit (None for none); return the one until now."""
        before = self._limits.get(account)
        self._limits[account] = limit
        return before

    def rename_account(self, old, new):
        """Move the limit and what has left today to the new name."""
        for by_name in (self._limits, self._left_today):
            move_key(by_name, old, new)

    def require_within_limit(self, account, amount):
        """Refuse if `amount` more may not leave the account today."""
        limit = self._limits.get(account)
        if limit is not None and self._left_today.get(account, 0) + amount > limit:
            raise Refused("over_daily_limit")

    def count_leaving(self, account, amount):
        """Count `amount` as gone today, or refuse it."""
        self.require_within_limit(account, amount)
        self._left_today[account] = self._left_today.get(account, 0) + amount
