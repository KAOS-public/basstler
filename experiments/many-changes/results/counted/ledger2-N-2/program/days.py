"""The days: which one it is, and how much money may leave an account on it."""

from errors import Refused
from renaming import move_key


class Days:
    def __init__(self):
        self.today = 1
        self._limits = {}  # account -> most that may leave it in one day, if set
        self._spent = {}  # account -> what has left it today, fees not counted

    def next(self):
        """Goes to the next day and returns its number."""
        self.today += 1
        self._spent.clear()
        return self.today

    def rename(self, old, new):
        """Keeps the limit of an account and what has left it under its new name."""
        move_key(self._limits, old, new)
        move_key(self._spent, old, new)

    def check_later(self, day):
        """Refuses anything but the number of a day after today."""
        if type(day) is not int or day <= self.today:
            raise Refused("bad_day")

    def check_reached(self, day):
        """Refuses anything but the number of a day up to today."""
        if type(day) is not int or not 1 <= day <= self.today:
            raise Refused("bad_day")

    def set_limit(self, account, limit):
        """Sets the daily limit and returns the one valid until now.

        None stands for no limit.
        """
        before = self._limits.get(account)
        self._limits[account] = limit
        return before

    def check(self, account, amount):
        """Refuses to let more money leave an account than its limit allows today."""
        limit = self._limits.get(account)
        if limit is not None and self._spent.get(account, 0) + amount > limit:
            raise Refused("over_daily_limit")

    def spend(self, account, amount):
        """Counts money that leaves an account, unless the limit forbids it."""
        self.check(account, amount)
        self._spent[account] = self._spent.get(account, 0) + amount
