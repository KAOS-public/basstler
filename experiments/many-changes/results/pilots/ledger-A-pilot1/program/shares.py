def divide(amount, weights):
    """Divides whole cents by weight into shares that add up to the amount.

    Each share is rounded down. The cents left over go, one each, to the shares
    that lost the most by that, and to the earlier one when they lost the same.
    """
    total_weight = sum(weights)
    # What a share lost is counted in parts of `total_weight`, so it stays exact.
    shares, losses = map(
        list, zip(*(divmod(amount * weight, total_weight) for weight in weights))
    )
    # sorted() is stable: equal losses stay in their order.
    by_loss = sorted(range(len(shares)), key=lambda position: -losses[position])
    for position in by_loss[: amount - sum(shares)]:
        shares[position] += 1
    return shares
