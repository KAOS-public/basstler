"""The days: which one it is, the daily limits and what has left each account today."""

from refusal import Refused


class Days:
    def __init__(self):
        self.today = 1
        self._limits = {}
        self._left_today = {}

    def next(self):
        """Go to the next day and return its number."""
        self.today += 1
        self._left_today = {}
        return self.today

    def check_later(self, day):
        """Refuse a day that is not after today; `day` can be any JSON value."""
        # type() rather than isinstance(): JSON true arrives as a bool, an int subclass.
        if type(day) is not int or day <= self.today:
            raise Refused("bad_day")

    def check_reached(self, day):
        """Refuse what is not a day from day 1 to today; `day` can be any JSON value."""
        # type() rather than isinstance(): JSON true arrives as a bool, an int subclass.
        if type(day) is not int or not 1 <= day <= self.today:
            raise Refused("bad_day")

    def set_limit(self, account, cents):
        """Set the daily limit, None for no limit, and return the one until then."""
        before = self._limits.get(account)
        self._limits[account] = cents
        return before

    def rename(self, account, name):
        """Move the daily limit and what has left today to the new name of the account."""
        for table in (self._limits, self._left_today):
            if account in table:
                table[name] = table.pop(account)

    def check_limit(self, account, cents):
        """Refuse if this much more may not leave the account today."""
        limit = self._limits.get(account)
        if limit is None or cents == 0:
            return
        if self._left_today.get(account, 0) + cents > limit:
            raise Refused("over_daily_limit")

    def note_leaving(self, account, cents):
        """Count money that has left the account today."""
        self._left_today[account] = self._left_today.get(account, 0) + cents
