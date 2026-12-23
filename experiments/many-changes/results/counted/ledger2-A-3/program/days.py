"""The days, and how much money may leave an account in one of them."""

from errors import Refused
from renaming import rename_key


class Days:
    """Counts the days and what has left each account on the present one."""

    def __init__(self):
        self.today = 1
        self._limits = {}  # account name -> amount, or None for no limit
        self._spent = {}  # account name -> what has left it today

    def start_next(self):
        """Go to the next day; return its number."""
        self.today += 1
        self._spent.clear()
        return self.today

    def rename(self, old, new):
        """Move the account's limit and what has left it today to the new name."""
        rename_key(self._limits, old, new)
        rename_key(self._spent, old, new)

    def set_limit(self, name, limit):
        """Set the account's daily limit; return the one valid until now."""
        before = self._limits.get(name)
        self._limits[name] = limit
        return before

    def check_within_limit(self, name, amount):
        """Refuse an amount that may not leave the account today."""
        limit = self._limits.get(name)
        if limit is not None and self._spent.get(name, 0) + amount > limit:
            raise Refused("over_daily_limit")

    def spend(self, name, amount):
        """Count money that leaves the account, unless that is over the limit."""
        self.check_within_limit(name, amount)
        self._spent[name] = self._spent.get(name, 0) + amount
