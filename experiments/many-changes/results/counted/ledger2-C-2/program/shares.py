"""How an amount is divided by weight."""


def shares_by_weight(amount, weights):
    """Divide the amount into whole cents, one share for each weight.

    Each share is rounded down first. The cents left over go, one each, to the shares that lost the most by rounding,
    the earlier one first among equals (`sorted` keeps their order).
    """
    whole = sum(weights)
    shares = [amount * weight // whole for weight in weights]
    lost = [amount * weight % whole for weight in weights]
    for at in sorted(range(len(weights)), key=lambda at: -lost[at])[:amount - sum(shares)]:
        shares[at] += 1
    return shares
