"""The money set aside on accounts: the holds that have not ended."""

import itertools
from typing import NamedTuple


class Hold(NamedTuple):
    number: int
    account: str
    amount: int


class Holds:
    def __init__(self):
        # The holds that have not ended, by number, oldest first.
        self._holds = {}
        # One count for all accounts together.
        self._numbers = itertools.count(1)

    def add(self, account, amount):
        """Start a hold and return its number."""
        number = next(self._numbers)
        self._holds[number] = Hold(number, account, amount)
        return number

    def find(self, number):
        """Return the hold with this number; None if there is none or it ended."""
        # Only an int is a number: true and 1.0 would otherwise find hold 1.
        return self._holds.get(number) if type(number) is int else None

    def end(self, number):
        del self._holds[number]

    def rename(self, old, new):
        """Move the holds of an account to its new name."""
        for hold in self.of_account(old):
            # Replacing a value keeps its place in the order of the dict.
            self._holds[hold.number] = hold._replace(account=new)

    def of_account(self, account):
        """Return the holds of an account, highest number first."""
        return [
            hold
            for hold in reversed(self._holds.values())
            if hold.account == account
        ]

    def total_of(self, account):
        return sum(hold.amount for hold in self.of_account(account))
