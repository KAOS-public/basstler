"""Money set aside on accounts, until it is released or captured."""

from typing import NamedTuple

from numbered import Numbered


class Hold(NamedTuple):
    number: int
    account: str
    amount: int


class Holds(Numbered):
    """The holds that have not ended. Numbers count over all accounts."""

    def add(self, account, amount):
        """Start a hold and return its number."""
        return self._start(Hold, account, amount)

    def rename(self, account, new_name):
        """Move the holds of the account to its new name."""
        self._change_each(
            lambda hold: (
                hold._replace(account=new_name) if hold.account == account else hold
            )
        )

    def of(self, account):
        """The holds of the account, the highest number first."""
        return [hold for hold in self.newest_first() if hold.account == account]

    def total(self, account):
        return sum(hold.amount for hold in self.of(account))
