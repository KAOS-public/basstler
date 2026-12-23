"""What happened on one account on one day, read from its history."""

# A history is oldest first, so its days never go down.


def day_figures(entries, day, fee_kind):
    """Return start, in, out, fees and end of the account on this day.

    Money in and out is told apart by its sign; what left as a fee is counted
    in "fees" instead of "out". None of the three has a minus sign.
    """
    of_day = [entry for entry in entries if entry["day"] == day]
    left = [entry for entry in of_day if entry["amount"] < 0]
    fees = [entry for entry in left if entry["kind"] == fee_kind]
    paid = -sum(entry["amount"] for entry in fees)
    return {
        "start": _balance_before(entries, day),
        "in": sum(entry["amount"] for entry in of_day if entry["amount"] > 0),
        "out": -sum(entry["amount"] for entry in left) - paid,
        "fees": paid,
        "end": _balance_before(entries, day + 1),
    }


def _balance_before(entries, day):
    """Return the balance the account had when this day began."""
    earlier = [entry["balance"] for entry in entries if entry["day"] < day]
    return earlier[-1] if earlier else 0
