"""The money set aside on accounts: the holds that have not ended."""

from typing import NamedTuple

from refusal import Refused


class Hold(NamedTuple):
    account: str
    cents: int


class Holds:
    def __init__(self):
        self._open = {}
        self._last_number = 0

    def add(self, account, cents):
        """Start a hold and return its number."""
        self._last_number += 1
        self._open[self._last_number] = Hold(account, cents)
        return self._last_number

    def get(self, number):
        """Return the hold with this number; `number` can be any JSON value."""
        # type() first: true and 1.0 would otherwise find hold 1, and a list cannot be a key.
        if type(number) is not int or number not in self._open:
            raise Refused("unknown_hold")
        return self._open[number]

    def end(self, number):
        del self._open[number]

    def rename(self, account, name):
        """Move the holds of the account to its new name; their numbers stay."""
        self._open = {
            number: hold._replace(account=name) if hold.account == account else hold
            for number, hold in self._open.items()
        }

    def of(self, account):
        """Return number and amount of each hold on the account, highest number first."""
        return [
            {"hold": number, "amount": hold.cents}
            for number, hold in sorted(self._open.items(), reverse=True)
            if hold.account == account
        ]

    def total(self, account):
        """Return how much money is held on the account."""
        return sum(hold.cents for hold in self._open.values() if hold.account == account)
