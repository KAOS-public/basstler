"""The current day and how much money may leave an account on one day.

This module only counts. Accounts decides which changes are money leaving an
account and asks require_within before it lets them happen.
"""

import collections

from checks import Refused
from renaming import move_key


class Days:
    def __init__(self):
        self.today = 1
        # Only the accounts that have a daily limit.
        self._limits = {}
        # What has left each account today, with or without a limit.
        self._gone = collections.Counter()

    def next(self):
        """Go to the next day and return its number."""
        self.today += 1
        self._gone.clear()
        return self.today

    def require_later(self, day):
        """Refuse unless day is the number of a day still to come."""
        # type() rather than isinstance(), so that true is no day.
        if type(day) is not int or day <= self.today:
            raise Refused("bad_day")

    def require_begun(self, day):
        """Refuse unless day is the number of today or of an earlier day."""
        if type(day) is not int or not 1 <= day <= self.today:
            raise Refused("bad_day")

    def set_limit(self, account, cents):
        """Set the daily limit, None for none, and return the one before."""
        before = self._limits.pop(account, None)
        if cents is not None:
            self._limits[account] = cents
        return before

    def rename(self, old, new):
        move_key(self._limits, old, new)
        move_key(self._gone, old, new)

    def rest(self, account):
        """Return what may still leave the account today, None for no bound."""
        if account not in self._limits:
            return None
        # A limit can be set below what has already left.
        return max(self._limits[account] - self._gone[account], 0)

    def require_within(self, account, cents):
        rest = self.rest(account)
        if rest is not None and cents > rest:
            raise Refused("over_daily_limit")

    def count(self, account, cents):
        """Note that cents have left the account today."""
        self._gone[account] += cents
