"""Divides an amount of whole cents by weight."""


def divide(amount, weights):
    """Return one share per weight, in their order; they add up to the amount.

    Each share is first rounded down. The cents left over go, one each, to the
    shares that lost the most by rounding, the earlier one first among equals.
    """
    whole = sum(weights)
    shares, losses = zip(*(divmod(amount * weight, whole) for weight in weights))
    shares = list(shares)
    # sorted() is stable, also in reverse, so equal losses keep their order.
    by_loss = sorted(range(len(shares)), key=losses.__getitem__, reverse=True)
    for index in by_loss[: amount - sum(shares)]:
        shares[index] += 1
    return shares
