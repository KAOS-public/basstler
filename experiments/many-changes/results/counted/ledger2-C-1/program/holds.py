"""The money set aside on the accounts."""

from numbered import Numbered


class Holds(Numbered):
    """The holds that have not ended, numbered over all accounts; each is the account and the amount."""

    def of(self, account):
        """Number and amount of each hold of the account, highest number first."""
        return [(number, amount) for number, (name, amount) in reversed(self.live.items()) if name == account]

    def rename(self, old, new):
        for number, (name, amount) in self.live.items():
            if name == old:
                self.live[number] = (new, amount)

    def total(self, account):
        return sum(amount for _, amount in self.of(account))
