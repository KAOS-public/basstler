"""Dividing an amount of money by weights."""


def divide(cents, weights):
    """Return the shares of the amount in whole cents, in the order of weights.

    Each share is rounded down. The cents left over go, one each, to the shares
    that lost the most by this, and to the earlier one of equal losers.
    """
    total = sum(weights)
    shares = [cents * weight // total for weight in weights]
    # What each share lost, counted in total-ths of a cent to stay exact.
    lost = [cents * weight % total for weight in weights]
    # sorted() keeps the earlier of two equal ones first.
    by_loss = sorted(range(len(weights)), key=lambda position: -lost[position])
    for position in by_loss[: cents - sum(shares)]:
        shares[position] += 1
    return shares
