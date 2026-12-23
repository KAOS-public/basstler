from typing import NamedTuple

from errors import Refused


class Hold(NamedTuple):
    account: str
    amount: int


class Holds:
    """The holds that have not ended, numbered 1, 2, 3, ... over all accounts."""

    def __init__(self):
        self._open = {}
        self._last_number = 0

    def add(self, account, amount):
        self._last_number += 1
        self._open[self._last_number] = Hold(account, amount)
        return self._last_number

    def find(self, number):
        # type() first: JSON true and 1.0 must not find hold 1, a list cannot be a key.
        if type(number) is not int or number not in self._open:
            raise Refused("unknown_hold")
        return self._open[number]

    def end(self, number):
        self.find(number)  # Refuses an unknown or ended hold.
        del self._open[number]

    def rename_account(self, account, new_name):
        for number, hold in self._open.items():
            if hold.account == account:
                self._open[number] = hold._replace(account=new_name)

    def total_on(self, account, leaving_out=None):
        """The money held on the account, not counting the hold `leaving_out`."""
        return sum(
            hold.amount
            for number, hold in self._open.items()
            if hold.account == account and number != leaving_out
        )
