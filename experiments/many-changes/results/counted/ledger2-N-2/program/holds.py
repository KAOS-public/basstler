"""The holds: money set aside in accounts, each under its own number."""

from numbered import Numbered


class Holds(Numbered):
    """Each item is (account, amount); numbers count over all accounts together."""

    unknown = "unknown_hold"

    def total(self, account):
        return sum(entry["amount"] for entry in self.entries(account))

    def rename(self, old, new):
        self.change_all(
            lambda item: (new, item[1]) if item[0] == old else item
        )

    def entries(self, account):
        """The holds of an account, highest number first."""
        return [
            {"hold": number, "amount": amount}
            for number, (holder, amount) in self.highest_first()
            if holder == account
        ]
