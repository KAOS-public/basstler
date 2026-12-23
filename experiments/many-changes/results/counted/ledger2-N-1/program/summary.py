"""What happened to the money of one account on one day."""

from ledger import leaves


def day_summary(entries, day):
    """Sum up the history entries of an account for the day.

    `out` and `fees` are what left the account, written without a minus sign.
    """
    start = sum(entry["amount"] for entry in entries if entry["day"] < day)
    money_in = out = fees = 0
    for entry in entries:
        if entry["day"] != day:
            continue
        amount = entry["amount"]
        if amount > 0:
            money_in += amount
        elif leaves(amount, entry["kind"]):
            out -= amount
        else:
            fees -= amount
    end = start + money_in - out - fees
    return {"start": start, "in": money_in, "out": out, "fees": fees, "end": end}
