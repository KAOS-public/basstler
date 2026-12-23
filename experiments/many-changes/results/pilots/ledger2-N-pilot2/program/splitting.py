"""How an amount is divided by weights."""


def divide(amount, weights):
    """Return one share of whole cents per weight; together they are `amount`.

    Each share is first rounded down. The cents left over go, one each, to the
    shares that lost the most by that, the earlier one first among equals.
    """
    whole = sum(weights)
    shares = [amount * weight // whole for weight in weights]
    lost = [amount * weight % whole for weight in weights]
    # sorted() keeps equals in their order, also with reverse=True.
    by_loss = sorted(range(len(weights)), key=lost.__getitem__, reverse=True)
    for position in by_loss[: amount - sum(shares)]:
        shares[position] += 1
    return shares
