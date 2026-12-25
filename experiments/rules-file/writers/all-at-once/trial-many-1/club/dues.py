"""What members owe and still have to pay. All amounts are in cents."""


def fee_in(club, group, year):
    """The fee of the latest year up to the given one that has one."""
    years = [y for g, y in club.fees if g == group and y <= year]
    return club.fees[group, max(years)].cents if years else 0


def discounted(club, member, cents):
    """The amount after the member's discount, half a cent rounded up."""
    discount = club.discounts.get(member)
    percent = discount.percent if discount else 0
    return (cents * (100 - percent) + 50) // 100


def owed(club, member, year):
    fees = sum(
        fee_in(club, join.group, year)
        for join in club.joins.values()
        if join.member == member and join.covers(year)
    )
    return discounted(club, member, fees)


def paid(club, year, member=None):
    """The payments for a year, of one member or of all."""
    return sum(
        payment.cents
        for payment in club.payments
        if payment.year == year and member in (None, payment.member)
    )


def still_due(club, member, year):
    return owed(club, member, year) - paid(club, year, member)


def positive_amounts(club, amount_of, year, members):
    """(member, amount) for those of the members with an amount above zero."""
    amounts = [(m, amount_of(club, m.id, year)) for m in members]
    return [(member, amount) for member, amount in amounts if amount > 0]


def total(amounts):
    return sum(amount for _, amount in amounts)
