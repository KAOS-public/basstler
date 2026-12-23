"""The record of every change of a balance."""

import itertools
from collections import defaultdict

# The kind of the entries that pay and receive a fee.
FEE = "fee"


class History:
    def __init__(self):
        self._entries = defaultdict(list)
        # One count for all accounts together.
        self._numbers = itertools.count(1)

    def record(self, day, account, kind, amount, balance):
        """Add the entry for one change; a change of zero cents is none."""
        if amount == 0:
            return
        entry = {
            "number": next(self._numbers),
            "kind": kind,
            "amount": amount,
            "balance": balance,
            "day": day,
        }
        self._entries[account].append(entry)

    def rename(self, old, new):
        """Give the entries of an account to its new name, which has none."""
        if old in self._entries:
            self._entries[new] = self._entries.pop(old)

    def paid_out(self, account, day):
        """Return how much money left an account on a day, fees not counted."""
        return -sum(
            entry["amount"]
            for entry in self._entries.get(account, [])
            if entry["day"] == day and entry["kind"] != FEE and entry["amount"] < 0
        )

    def day_summary(self, account, day):
        """Return the balances around a day and what came in and left on it."""
        entries = self._entries.get(account, [])
        # Days never go back, so the entries are in the order of their days.
        earlier = [entry for entry in entries if entry["day"] < day]
        of_day = [entry for entry in entries if entry["day"] == day]
        start = earlier[-1]["balance"] if earlier else 0
        return {
            "start": start,
            "in": sum(entry["amount"] for entry in of_day if entry["amount"] > 0),
            "out": self.paid_out(account, day),
            # A fee entry with a positive amount is one received: it is "in".
            "fees": -sum(
                entry["amount"]
                for entry in of_day
                if entry["kind"] == FEE and entry["amount"] < 0
            ),
            "end": of_day[-1]["balance"] if of_day else start,
        }

    def entries_of(self, account):
        """Return copies of the entries of an account, oldest first."""
        return [dict(entry) for entry in self._entries.get(account, [])]
