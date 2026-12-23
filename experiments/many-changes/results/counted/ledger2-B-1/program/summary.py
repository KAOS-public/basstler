"""What happened on an account on one day, worked out from its entries."""

from bank import FEE_KIND


def day_summary(entries, day):
    """Balance before and after `day`, and what came in, left and was paid as fees.

    `entries` are all of one account, oldest first, so their days never go down.
    """
    start = _balance_before(entries, day)
    todays = [entry for entry in entries if entry["day"] == day]
    came_in = sum(entry["amount"] for entry in todays if entry["amount"] > 0)
    fees = _taken([entry for entry in todays if entry["kind"] == FEE_KIND])
    out = _taken([entry for entry in todays if entry["kind"] != FEE_KIND])
    return {
        "start": start,
        "in": came_in,
        "out": out,
        "fees": fees,
        "end": start + came_in - out - fees,
    }


def _balance_before(entries, day):
    earlier = [entry["balance"] for entry in entries if entry["day"] < day]
    return earlier[-1] if earlier else 0  # a new account holds nothing


def _taken(entries):
    """What the entries took out of the account, without a minus sign."""
    return -sum(entry["amount"] for entry in entries if entry["amount"] < 0)
