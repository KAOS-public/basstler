"""The division of an amount by weight."""


def divide(amount, weights):
    """The whole shares of amount, in the order of the weights; together they are exactly amount.

    Each share is rounded down first. The cents left over go, one each, to the shares that lost the most by that, and
    to the earlier one when they lost the same.
    """
    whole = sum(weights)
    shares = [amount * weight // whole for weight in weights]
    # sorted() keeps the order of equals, so the earlier share comes first among those that lost the same
    by_loss = sorted(range(len(weights)), key=lambda i: amount * weights[i] % whole, reverse=True)
    for i in by_loss[: amount - sum(shares)]:
        shares[i] += 1
    return shares
