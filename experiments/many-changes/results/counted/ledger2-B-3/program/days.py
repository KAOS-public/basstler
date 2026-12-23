"""The current day, and how much money may leave each account in one day."""

from errors import Refused
from mappings import move_key


def _is_whole(value):
    # type() rather than isinstance(): JSON true arrives as a kind of int.
    return type(value) is int


class Days:
    def __init__(self):
        self.today = 1
        self._limits = {}  # per account that has been given one; None: no limit
        self._spent = {}  # per account, what has left it today, without fees

    def next(self):
        self.today += 1
        self._spent.clear()
        return self.today

    def rename(self, old, new):
        """The daily limit and what left today go with the account."""
        move_key(self._limits, old, new)
        move_key(self._spent, old, new)

    def check_later(self, day):
        """Refuse what is not the number of a day after today."""
        if not _is_whole(day) or day <= self.today:
            raise Refused("bad_day")

    def check_reached(self, day):
        """Refuse what is not the number of a day from the first to today."""
        if not _is_whole(day) or not 1 <= day <= self.today:
            raise Refused("bad_day")

    def set_limit(self, name, limit):
        """Set the daily limit and return the one valid until now."""
        before = self._limits.get(name)
        self._limits[name] = limit
        return before

    def check(self, name, amount):
        """Refuse if `amount` may not leave the account any more today."""
        limit = self._limits.get(name)
        if limit is not None and self._spent.get(name, 0) + amount > limit:
            raise Refused("over_daily_limit")

    def spend(self, name, amount):
        self.check(name, amount)
        self._spent[name] = self._spent.get(name, 0) + amount
