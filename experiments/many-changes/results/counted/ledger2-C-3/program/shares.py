"""Dividing an amount by weight into whole cents."""


def divided(amount, weights):
    """The shares of the amount, one for each weight and in their order, which add up to the amount.

    Each share is rounded down; the cents left over go, one each, to the shares that lost the most by
    this, to the earlier one of those that lost the same.
    """
    whole = sum(weights)
    parts = [divmod(amount * weight, whole) for weight in weights]
    shares = [share for share, _ in parts]
    # Sorting keeps the order of those with the same loss.
    by_loss = sorted(range(len(parts)), key=lambda at: -parts[at][1])
    for at in by_loss[:amount - sum(shares)]:
        shares[at] += 1
    return shares
