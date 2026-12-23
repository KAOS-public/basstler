"""Money set aside: the holds that have not ended."""

from numbered import Numbered


class Holds(Numbered):
    # Each thing is (account, amount).
    unknown = "unknown_hold"

    def add(self, account, amount):
        """Starts a hold and returns its number."""
        return self._start((account, amount))

    def rename(self, old, new):
        self._update_each(
            lambda hold: (new, hold[1]) if hold[0] == old else hold
        )

    def holds_of(self, account):
        """The holds of one account, highest number first."""
        return [
            {"hold": number, "amount": amount}
            for number, (holder, amount) in self._newest_first()
            if holder == account
        ]

    def total_of(self, account, without=None):
        """All that is held of an account, not counting the hold `without`."""
        return sum(
            each["amount"]
            for each in self.holds_of(account)
            if each["hold"] != without
        )
