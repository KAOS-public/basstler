"""What happened to one account on one day, read from its history."""


def day_summary(entries, day):
    """The balances before and after the day, and what came in, went out and was paid in fees on it.

    `entries` is the whole history of the account, oldest first. The last three are written without a minus sign.
    """
    today = [entry for entry in entries if entry["day"] == day]
    left = [entry for entry in today if entry["amount"] < 0]
    return {
        "start": _balance_after([entry for entry in entries if entry["day"] < day]),
        "in": sum(entry["amount"] for entry in today if entry["amount"] > 0),
        "out": -sum(entry["amount"] for entry in left if entry["kind"] != "fee"),
        "fees": -sum(entry["amount"] for entry in left if entry["kind"] == "fee"),
        "end": _balance_after([entry for entry in entries if entry["day"] <= day]),
    }


def _balance_after(entries):
    """The balance after the last of these first entries of an account; a new account has 0."""
    return entries[-1]["balance"] if entries else 0
