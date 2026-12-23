"""What happened to one account on one day, worked out from its history."""


def summarize(entries, day, fee_kind):
    """The balances around `day` and the money that moved on it.

    `entries` is the whole history of the account, oldest first. Money that
    left in an entry of `fee_kind` is counted as fees, not as `out`.
    """
    start = _last_balance([e for e in entries if e["day"] < day], 0)
    of_day = [e for e in entries if e["day"] == day]
    return {
        "start": start,
        **_money_moved(of_day, fee_kind),
        "end": _last_balance(of_day, start),
    }


def _money_moved(entries, fee_kind):
    """What came in, went out and was paid as fees, none with a minus sign."""
    left = [e for e in entries if e["amount"] < 0]
    return {
        "in": sum(e["amount"] for e in entries if e["amount"] > 0),
        "out": -sum(e["amount"] for e in left if e["kind"] != fee_kind),
        "fees": -sum(e["amount"] for e in left if e["kind"] == fee_kind),
    }


def _last_balance(entries, otherwise):
    """The balance after the last of the entries, or `otherwise` if none."""
    return entries[-1]["balance"] if entries else otherwise
