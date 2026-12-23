"""What the entries of a history say about one day."""


def day_totals(entries, day):
    """The balance before and after the day, and what came in, left and was paid as fees on it.

    `entries` is the whole history of an account, oldest first.
    """
    earlier = [entry["balance"] for entry in entries if entry["day"] < day]
    start = earlier[-1] if earlier else 0
    today = [entry for entry in entries if entry["day"] == day]
    came_in = sum(entry["amount"] for entry in today if entry["amount"] > 0)
    taken = [entry for entry in today if entry["amount"] < 0]
    fees = -sum(entry["amount"] for entry in taken if entry["kind"] == "fee")
    out = -sum(entry["amount"] for entry in taken) - fees
    return {"start": start, "in": came_in, "out": out, "fees": fees, "end": start + came_in - out - fees}
