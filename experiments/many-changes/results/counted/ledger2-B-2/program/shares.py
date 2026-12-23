"""Dividing an amount of money by weights."""


def divide(cents, weights):
    """Return one share of `cents` per weight, in their order; together they are all of it.

    Each share is rounded down first. The cents left over go, one each, to the shares that lost
    the most by rounding, the earlier one first when they lost the same.
    """
    total = sum(weights)
    parts = [divmod(cents * weight, total) for weight in weights]
    shares = [share for share, _ in parts]
    # sorted() keeps the order of equals, so the earlier share comes first.
    by_loss = sorted(range(len(parts)), key=lambda index: parts[index][1], reverse=True)
    for index in by_loss[:cents - sum(shares)]:
        shares[index] += 1
    return shares
