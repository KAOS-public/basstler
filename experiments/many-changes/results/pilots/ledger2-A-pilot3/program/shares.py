"""Dividing an amount of whole cents by weights."""


def split_by_weight(amount, weights):
    """The share of each weight, in their order; together they are `amount`.

    Each share is first rounded down. The cents left over go, one each, to the
    shares that lost the most by this, among equals to the earlier one.
    """
    whole = sum(weights)
    shares = [amount * weight // whole for weight in weights]
    lost = [amount * weight % whole for weight in weights]
    # sorted() keeps the order of equals, so the earlier one comes first.
    most_lost = sorted(range(len(weights)), key=lambda position: -lost[position])
    for position in most_lost[: amount - sum(shares)]:
        shares[position] += 1
    return shares
