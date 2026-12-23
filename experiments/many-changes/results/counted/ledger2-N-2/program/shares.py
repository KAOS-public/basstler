"""Dividing an amount by weights into whole cents."""


def divide(amount, weights):
    """The shares of `amount`, one for each weight, which add up to it."""
    total = sum(weights)
    parts = [divmod(amount * weight, total) for weight in weights]
    shares = [share for share, _ in parts]
    # sorted() keeps the order of equals, so of two that lost the same the
    # earlier one stays first.
    by_loss = sorted(range(len(parts)), key=lambda place: -parts[place][1])
    for place in by_loss[: amount - sum(shares)]:
        shares[place] += 1
    return shares
