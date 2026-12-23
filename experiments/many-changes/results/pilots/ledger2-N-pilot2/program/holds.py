"""The money set aside on accounts, one numbered hold at a time."""

from typing import NamedTuple

from numbered import Numbered
from renaming import renamed


class Hold(NamedTuple):
    account: str
    amount: int


class Holds(Numbered):
    """The holds that have not ended. Whether money suffices is up to `Bank`."""

    unknown = "unknown_hold"

    def total(self, account):
        """How much is on hold on the account."""
        return sum(
            hold.amount
            for hold in self._running.values()
            if hold.account == account
        )

    def rename_account(self, old, new):
        self.change_each(
            lambda hold: hold._replace(account=renamed(hold.account, old, new))
        )

    def of(self, account):
        """The holds of the account for an answer, highest number first."""
        return [
            {"hold": number, "amount": hold.amount}
            for number, hold in self.newest_first()
            if hold.account == account
        ]
