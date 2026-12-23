"""The holds that have not ended: money of an account that is set aside."""

from typing import NamedTuple

from numbered import Numbered


class Hold(NamedTuple):
    account: str
    amount: int


class Holds(Numbered):
    unknown = "unknown_hold"

    def add(self, account, amount):
        """The number of the new hold."""
        return self._keep(Hold(account, amount))

    def total(self, account):
        """How much money of the account is on hold."""
        return sum(hold.amount for hold in self._open.values() if hold.account == account)

    def listed(self, account):
        """The holds of the account, highest number first."""
        return [{"hold": number, "amount": hold.amount}
                for number, hold in self._newest_first() if hold.account == account]
