"""What happened on an account in one day, worked out from its entries."""

from bank import FEE


def day_summary(entries, day):
    """The fields `start`, `in`, `out`, `fees` and `end` of the day, from all entries of one account."""
    start = sum(entry["amount"] for entry in entries if entry["day"] < day)
    of_day = [entry for entry in entries if entry["day"] == day]
    came = sum(entry["amount"] for entry in of_day if entry["amount"] > 0)
    left = [entry for entry in of_day if entry["amount"] < 0]
    fees = -sum(entry["amount"] for entry in left if entry["kind"] == FEE)
    out = -sum(entry["amount"] for entry in left if entry["kind"] != FEE)
    return {"start": start, "in": came, "out": out, "fees": fees, "end": start + came - out - fees}
