"""What has happened to the balances: one entry for every change."""

from keys import move_key


class History:
    def __init__(self):
        self._entries = {}
        # Entries are numbered over all accounts together.
        self._last_number = 0

    def record(self, day, account, kind, amount, balance):
        """Notes a change of a balance; a change of zero cents is none."""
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
        self._entries.setdefault(account, []).append(entry)

    def rename(self, old, new):
        move_key(self._entries, old, new)

    def entries_of(self, account):
        """The entries of one account, oldest first."""
        return list(self._entries.get(account, []))

    def summary_of(self, account, day):
        """The balances around one day and what came in and left on it."""
        entries = self._entries.get(account, [])
        earlier = [entry for entry in entries if entry["day"] < day]
        of_day = [entry for entry in entries if entry["day"] == day]
        start = _balance_after(earlier, otherwise=0)
        return {
            "start": start,
            **_totals(of_day),
            "end": _balance_after(of_day, otherwise=start),
        }


def _balance_after(entries, otherwise):
    return entries[-1]["balance"] if entries else otherwise


def _totals(entries):
    """Money in, money out and fees paid, none of them with a minus sign."""
    totals = {"in": 0, "out": 0, "fees": 0}
    for entry in entries:
        totals[_total_of(entry)] += abs(entry["amount"])
    return totals


def _total_of(entry):
    """The total that an entry counts in; a fee received is money in."""
    if entry["amount"] > 0:
        return "in"
    return "fees" if entry["kind"] == "fee" else "out"
