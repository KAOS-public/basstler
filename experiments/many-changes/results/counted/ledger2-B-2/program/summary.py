"""What happened on one account on one day, worked out from its history."""


def day_figures(entries, day):
    """Return balance before and after the day, and what came in, left and was paid in fees.

    `entries` is the whole history of the account, oldest first.
    """
    start = _balance_after(entries, day - 1)
    on_day = [entry for entry in entries if entry["day"] == day]
    came_in = sum(entry["amount"] for entry in on_day if entry["amount"] > 0)
    fees = -sum(entry["amount"] for entry in on_day if _is_fee_paid(entry))
    end = _balance_after(entries, day)
    # All that neither came in nor was a fee has left the account.
    out = start + came_in - fees - end
    return {"start": start, "in": came_in, "out": out, "fees": fees, "end": end}


def _balance_after(entries, day):
    """Return the balance at the end of the day, 0 if nothing had happened by then."""
    balances = (entry["balance"] for entry in reversed(entries) if entry["day"] <= day)
    return next(balances, 0)


def _is_fee_paid(entry):
    """Whether the entry is a fee the account paid; the fees `bank` receives are money coming in."""
    return entry["kind"] == "fee" and entry["amount"] < 0
