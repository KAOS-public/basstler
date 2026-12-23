"""Dividing an amount by weights."""


def shares_by_weight(amount, weights):
    """Divide the amount into one share per weight, losing no cent.

    Each share is rounded down first. The cents left over go, one each, to the
    shares that lost the most by that, the earlier one among equals.
    """
    total = sum(weights)
    # Whole numbers only: floats would lose cents on large amounts.
    parts = [divmod(amount * weight, total) for weight in weights]
    shares = [share for share, _ in parts]
    # sorted() keeps the order of equals, so the earlier share comes first.
    most_lost = sorted(range(len(parts)), key=lambda i: -parts[i][1])
    for i in most_lost[: amount - sum(shares)]:
        shares[i] += 1
    return shares
