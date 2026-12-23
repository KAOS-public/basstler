from collections import Counter


class Days:
    """The present day, the daily limits and what has left each account today."""

    def __init__(self):
        self.today = 1
        # Accounts without an entry, or with None, have no daily limit.
        self._limits = {}
        self._left_today = Counter()

    def start_next(self):
        """Goes to the next day and returns its number."""
        self.today += 1
        self._left_today.clear()
        return self.today

    def set_limit(self, account, limit):
        self._limits[account] = limit

    def rename_account(self, account, new_name):
        for table in (self._limits, self._left_today):
            if account in table:
                table[new_name] = table.pop(account)

    def count_leaving(self, account, amount):
        self._left_today[account] += amount

    def is_over_limit(self, account, amount):
        """Whether the account may not let this much more leave it today."""
        limit = self._limits.get(account)
        return limit is not None and self._left_today[account] + amount > limit
