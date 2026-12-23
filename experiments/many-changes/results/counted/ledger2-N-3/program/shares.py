"""Dividing an amount of whole cents by weight."""


def shares_by_weight(amount, weights):
    """Divide `amount` by the weights into whole cents that add up to it.

    Each share is first rounded down. The cents left over go, one each, to the
    shares that lost the most by this, to the earlier one when they lost the
    same.
    """
    total = sum(weights)
    # Integers only, so it stays exact; the remainder is what a share lost.
    parts = [divmod(amount * weight, total) for weight in weights]
    shares = [share for share, _ in parts]
    # sorted() keeps the order of equals, so the earlier one comes first.
    by_loss = sorted(range(len(parts)), key=lambda at: -parts[at][1])
    for at in by_loss[: amount - sum(shares)]:
        shares[at] += 1
    return shares
