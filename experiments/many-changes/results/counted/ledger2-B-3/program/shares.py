"""Dividing an amount by weights, in whole cents."""


def divide(amount, weights):
    """The share of `amount` for each weight; the shares add up to it.

    Each is rounded down first. The cents left over go, one each, to those that
    lost the most by rounding, the earlier one first when they lost the same.
    """
    whole = sum(weights)
    shares = [amount * weight // whole for weight in weights]
    # What rounding took from each, counted in parts of `whole`.
    lost = [amount * weight % whole for weight in weights]
    # sorted() is stable, so equal losses stay in their order.
    by_loss = sorted(range(len(weights)), key=lambda i: -lost[i])
    for i in by_loss[:amount - sum(shares)]:
        shares[i] += 1
    return shares
