"""The money set aside on accounts, by the number of each hold."""

from numbered import Numbered


class Holds(Numbered):
    """The holds that have not ended, numbered over all accounts together.

    Each is kept as (account, amount).
    """

    def of(self, account):
        """Number and amount of each hold of the account, highest number first."""
        return [
            (number, amount)
            for number, (holder, amount) in self.highest_first()
            if holder == account
        ]

    def rename(self, old, new):
        """Move each hold of the account `old` to the name `new`."""
        for number, amount in self.of(old):
            self.replace(number, (new, amount))

    def total(self, account):
        return sum(amount for _, amount in self.of(account))
