"""What happened to the money of one account on one day."""


def day_summary(entries, day):
    """Sum up `day` from the entries of an account, which are oldest first."""
    earlier = [entry for entry in entries if entry["day"] < day]
    start = earlier[-1]["balance"] if earlier else 0
    changes = [entry for entry in entries if entry["day"] == day]
    received = sum(e["amount"] for e in changes if e["amount"] > 0)
    left_account = [e for e in changes if e["amount"] < 0]
    fees = -sum(e["amount"] for e in left_account if e["kind"] == "fee")
    paid = -sum(e["amount"] for e in left_account if e["kind"] != "fee")
    return {"start": start, "in": received, "out": paid, "fees": fees,
            "end": start + received - paid - fees}
