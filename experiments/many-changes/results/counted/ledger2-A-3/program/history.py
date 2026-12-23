"""The record of every change of a balance."""

from renaming import rename_key


class History:
    """Keeps the entries of all accounts and numbers them in one common count."""

    def __init__(self):
        self._entries = {}
        self._last_number = 0

    def record(self, name, day, kind, amount, balance):
        """Add an entry for the account; a change of zero cents is left out."""
        if amount == 0:
            return
        self._last_number += 1
        entry = {
            "number": self._last_number,
            "day": day,
            "kind": kind,
            "amount": amount,
            "balance": balance,
        }
        self._entries.setdefault(name, []).append(entry)

    def rename(self, old, new):
        rename_key(self._entries, old, new)

    def day_summary(self, name, day):
        """Return the account's balance around the day and what moved on it."""
        until_then = [e for e in self._entries.get(name, []) if e["day"] <= day]
        end = until_then[-1]["balance"] if until_then else 0
        received = paid = fees = 0
        for entry in (e for e in until_then if e["day"] == day):
            amount = entry["amount"]
            if amount > 0:  # also the fees that reach the bank
                received += amount
            elif entry["kind"] == "fee":
                fees -= amount
            else:
                paid -= amount
        return {
            "start": end - received + paid + fees,
            "in": received,
            "out": paid,
            "fees": fees,
            "end": end,
        }

    def entries(self, name):
        """Return the account's entries, oldest first."""
        return [dict(entry) for entry in self._entries.get(name, [])]
