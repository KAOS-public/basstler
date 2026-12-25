"""The bill of a booking and the money received for it."""
from model import CANCELLED, ONE_DAY, Refused

EXTRA_BED_PRICE = 1500
LONG_STAYS = ((28, 25), (7, 10))  # (fewest nights, percent off), longest first
LATE_CANCEL_DAYS = 7
LATE_CANCEL_PERCENT = 50


def percentage(amount, percent):
    """percent of amount, to the nearest cent, halves up (neither is negative)."""
    return (amount * percent + 50) // 100


def line(text, amount):
    return {"text": text, "amount": amount}


def night_price(house, price, day):
    for season in house.seasons.values():
        if season.first <= day <= season.last:
            return percentage(price, 100 + season.percent)
    return price


def nights_amount(house, booking):
    return sum(night_price(house, booking.price, booking.start + ONE_DAY * i)
               for i in range(booking.nights))


def long_stay_lines(nights, amount):
    for fewest, percent in LONG_STAYS:
        if nights >= fewest:
            return [line("long stay", -percentage(amount, percent))]
    return []


def stay_lines(house, booking):
    amount = nights_amount(house, booking)
    lines = [line("nights", amount)]
    if booking.extra_bed:
        lines.append(line("extra bed", EXTRA_BED_PRICE * booking.nights))
    return lines + long_stay_lines(booking.nights, amount) + booking.extras


def bill_lines(house, booking):
    if booking.status == CANCELLED:
        return [line("cancellation", booking.fee)] if booking.fee else []
    if booking.final_lines is not None:
        return booking.final_lines
    return stay_lines(house, booking)


def total(house, booking):
    return sum(entry["amount"] for entry in bill_lines(house, booking))


def due(house, booking):
    return total(house, booking) - booking.paid


def late_fee(house, booking, cancelled_on):
    if cancelled_on is None or (booking.start - cancelled_on).days >= LATE_CANCEL_DAYS:
        return 0
    return percentage(nights_amount(house, booking), LATE_CANCEL_PERCENT)


def bill(house, args):
    booking = house.booking(args["booking"])
    return {"booking": booking.number, "guest": house.guests[booking.guest].name,
            "lines": bill_lines(house, booking), "total": total(house, booking),
            "paid": booking.paid, "due": due(house, booking)}


def pay(house, args):
    booking = house.booking(args["booking"])
    if args["amount"] > due(house, booking):
        raise Refused("too much")
    booking.paid += args["amount"]
    return {"due": due(house, booking)}


def refund(house, args):
    booking = house.booking(args["booking"])
    surplus = -due(house, booking)
    if surplus <= 0:
        raise Refused("nothing to refund")
    booking.paid -= surplus
    return {"refunded": surplus}
