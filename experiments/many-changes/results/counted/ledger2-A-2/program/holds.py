"""The money set aside on accounts, one hold at a time.

A hold is under way until it is ended. This module does not judge whether an
account has enough money for a hold; Accounts does that before adding one.
"""

from typing import NamedTuple

from numbered import Numbered


class Hold(NamedTuple):
    account: str
    amount: int


class Holds(Numbered):
    """The holds of all accounts together, in one sequence of numbers."""

    unknown = "unknown_hold"

    def of(self, account):
        """Return number and amount of the account's holds, newest first."""
        return [
            (number, hold.amount)
            for number, hold in self.newest_first()
            if hold.account == account
        ]

    def rename(self, old, new):
        def renamed(hold):
            return hold._replace(account=new) if hold.account == old else hold

        self.change_each(renamed)

    def total(self, account):
        return sum(amount for _, amount in self.of(account))
