"""Booking, changing, cancelling, checking in and out."""
from dataclasses import replace

import billing
from catalog import register
from model import (BOOKED, CANCELLED, IN, OUT, Booking, Refused, check_has_nights, name_key)


def booking_entry(house, booking):
    return {"booking": booking.number, "room": booking.room,
            "guest": house.guests[booking.guest].name,
            "from": booking.start.isoformat(), "to": booking.end.isoformat(),
            "persons": booking.persons, "extra_bed": booking.extra_bed,
            "price": booking.price, "status": booking.status}


def check_stay(house, stay):
    """Refuses a booking that could not be stored as it is."""
    room = house.room(stay.room)
    check_has_nights(stay.start, stay.end)
    if house.is_occupied(stay.room, stay.start, stay.end, ignore=stay.number):
        raise Refused("room taken")
    if stay.persons > room.beds + stay.extra_bed:
        raise Refused("too many persons")
    if house.is_closed(stay.room, stay.start, stay.end):
        raise Refused("room closed")


def book(house, args):
    name = args["guest"]
    stay = Booking(args["room"], name_key(name), args["from"], args["to"],
                   args.get("persons", 1), args.get("extra_bed", False))
    try:
        check_stay(house, stay)
    except Refused as refusal:
        if str(refusal) == "room taken":
            note_turned_away(house, stay, name)
        raise
    register(house, name)
    stay.number = len(house.bookings) + 1
    stay.price = house.rooms[stay.room].price
    house.bookings[stay.number] = stay
    return {"booking": stay.number}


def note_turned_away(house, stay, written_name):
    guest = house.guests.get(stay.guest)
    house.turned_away.append({
        "room": stay.room, "guest": guest.name if guest else written_name,
        "from": stay.start.isoformat(), "to": stay.end.isoformat(),
        "persons": stay.persons})


def list_turned_away(house, args):
    return {"turned_away": [entry for entry in house.turned_away
                            if args.get("room", entry["room"]) == entry["room"]]}


def show_booking(house, args):
    return booking_entry(house, house.booking(args["booking"]))


def open_booking(house, args, closed_statuses):
    """The booking asked for, if it is neither cancelled nor in a closed status."""
    booking = house.booking(args["booking"])
    if booking.status == CANCELLED:
        raise Refused("booking cancelled")
    if booking.status in closed_statuses:
        raise Refused("wrong status")
    return booking


def change_booking(house, args):
    old = open_booking(house, args, (OUT,))
    if old.status == IN and args.get("from", old.start) != old.start:
        raise Refused("wrong status")
    new = replace(old, room=args.get("room", old.room),
                  start=args.get("from", old.start), end=args.get("to", old.end),
                  persons=args.get("persons", old.persons),
                  extra_bed=args.get("extra_bed", old.extra_bed))
    check_stay(house, new)
    if new.room != old.room:
        new.price = house.rooms[new.room].price
    house.bookings[new.number] = new
    return booking_entry(house, new)


def cancel(house, args):
    booking = open_booking(house, args, (IN, OUT))
    booking.fee = billing.late_fee(house, booking, args.get("on"))
    booking.status = CANCELLED
    return {"fee": booking.fee}


def add_extra(house, args):
    booking = open_booking(house, args, (OUT,))
    extra = house.extras.get(name_key(args["name"]))
    if extra is None:
        raise Refused("unknown extra")
    count = args.get("count", 1)
    booking.extras.append(billing.line(f"{count} x {extra.name}", count * extra.price))
    return {}


def booking_in_status(house, args, status):
    booking = house.booking(args["booking"])
    if booking.status != status:
        raise Refused("wrong status")
    return booking


def check_in(house, args):
    booking_in_status(house, args, BOOKED).status = IN
    return {}


def check_out(house, args):
    booking = booking_in_status(house, args, IN)
    if billing.due(house, booking) != 0:
        raise Refused("not settled")
    booking.final_lines = billing.bill_lines(house, booking)
    booking.status = OUT
    return {}


def matches(booking, args):
    guest = name_key(args["guest"]) if "guest" in args else booking.guest
    return (args.get("room", booking.room) == booking.room
            and guest == booking.guest
            and args.get("status", booking.status) == booking.status)


def list_bookings(house, args):
    return {"bookings": [booking_entry(house, b) for b in house.bookings_by_arrival()
                         if matches(b, args)]}
