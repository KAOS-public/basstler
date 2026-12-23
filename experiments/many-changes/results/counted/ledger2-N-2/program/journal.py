"""The history: one numbered entry for every change of a balance."""


from renaming import move_key

FEE_ENTRY = "fee"  # what the entries of a fee are called


def _money_of_day(entries):
    """What came in, what left except fees, and the fees paid, all without sign."""
    money = {"in": 0, "out": 0, "fees": 0}
    for entry in entries:
        amount = entry["amount"]
        if amount > 0:
            money["in"] += amount
        else:
            money["fees" if entry["kind"] == FEE_ENTRY else "out"] -= amount
    return money


class Journal:
    def __init__(self):
        self._entries = {}  # account -> its entries, oldest first
        self._last_number = 0  # counts over all accounts together

    def record(self, day, account, kind, amount, balance):
        self._last_number += 1
        entry = {
            "number": self._last_number,
            "kind": kind,
            "amount": amount,
            "balance": balance,
            "day": day,
        }
        self._entries.setdefault(account, []).append(entry)

    def rename(self, old, new):
        move_key(self._entries, old, new)

    def entries(self, account):
        return [dict(entry) for entry in self._entries.get(account, [])]

    def summary(self, account, day):
        """The balances of an account around a day, and the money moved on it."""
        entries = self._entries.get(account, [])
        earlier = [entry for entry in entries if entry["day"] < day]
        of_day = [entry for entry in entries if entry["day"] == day]
        start = earlier[-1]["balance"] if earlier else 0
        end = of_day[-1]["balance"] if of_day else start
        return {"start": start, **_money_of_day(of_day), "end": end}
