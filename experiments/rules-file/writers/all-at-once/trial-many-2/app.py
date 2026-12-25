"""Finds the action of a request, checks its fields and carries it out."""
import billing
import bookings
import catalog
import occupancy
from fields import (BOOKING, DATE, EXTRA_BED, NAME, PERSONS, PHONE, PRICE, ROOM, STATUS,
                    optional, required, whole)
from model import Refused

PAGING = [optional("skip", whole(0)), optional("limit", whole(1))]
THE_BOOKING = [required("booking", BOOKING)]
THE_STAY = [required("from", DATE), required("to", DATE)]
STAY_OPTIONS = [optional("persons", PERSONS), optional("extra_bed", EXTRA_BED)]

ACTIONS = {
    "add_room": (catalog.add_room, [
        required("room", ROOM), required("beds", whole(1, 10)), required("price", PRICE)]),
    "list_rooms": (catalog.list_rooms, []),
    "set_price": (catalog.set_price, [required("room", ROOM), required("price", PRICE)]),
    "set_guest": (catalog.set_guest, [required("guest", NAME), optional("phone", PHONE)]),
    "list_guests": (catalog.list_guests, []),
    "set_season": (catalog.set_season, [
        required("name", NAME), *THE_STAY, required("percent", whole(-90, 300))]),
    "list_seasons": (catalog.list_seasons, []),
    "set_extra": (catalog.set_extra, [required("name", NAME), required("price", PRICE)]),
    "list_extras": (catalog.list_extras, []),
    "book": (bookings.book, [
        required("room", ROOM), required("guest", NAME), *THE_STAY, *STAY_OPTIONS]),
    "show_booking": (bookings.show_booking, THE_BOOKING),
    "change_booking": (bookings.change_booking, [
        *THE_BOOKING, optional("room", ROOM), optional("from", DATE), optional("to", DATE),
        *STAY_OPTIONS]),
    "cancel": (bookings.cancel, [*THE_BOOKING, optional("on", DATE)]),
    "check_in": (bookings.check_in, THE_BOOKING),
    "check_out": (bookings.check_out, THE_BOOKING),
    "add_extra": (bookings.add_extra, [
        *THE_BOOKING, required("name", NAME), optional("count", whole(1, 100))]),
    "list_bookings": (bookings.list_bookings, [
        optional("room", ROOM), optional("guest", NAME), optional("status", STATUS)]),
    "list_turned_away": (bookings.list_turned_away, [optional("room", ROOM)]),
    "bill": (billing.bill, THE_BOOKING),
    "pay": (billing.pay, [*THE_BOOKING, required("amount", whole(1, 100_000_000))]),
    "refund": (billing.refund, THE_BOOKING),
    "close_room": (occupancy.close_room, [required("room", ROOM), *THE_STAY]),
    "open_room": (occupancy.open_room, [required("room", ROOM), required("from", DATE)]),
    "list_closures": (occupancy.list_closures, []),
    "free_rooms": (occupancy.free_rooms, [*THE_STAY, optional("persons", PERSONS)]),
    "day_sheet": (occupancy.day_sheet, [required("date", DATE)]),
}


def answer(house, request):
    try:
        return {"ok": True, **carry_out(house, request)}
    except Refused as refusal:
        return {"ok": False, "error": str(refusal)}


def carry_out(house, request):
    name = request.get("action")
    if not isinstance(name, str) or name not in ACTIONS:
        raise Refused("unknown action")
    handler, fields = ACTIONS[name]
    is_list = name.startswith("list_")
    args = read_fields(request, fields + PAGING if is_list else fields)
    result = handler(house, args)
    return one_part(result, args) if is_list else result


def read_fields(request, fields):
    """The fitting values of the fields that are given, checked in order."""
    args = {}
    for field in fields:
        value = field.read(request)
        if value is not None:
            args[field.name] = value
    return args


def one_part(result, args):
    """Cuts the single list of a list_ answer down to the part asked for."""
    [(key, entries)] = result.items()
    part = entries[args.get("skip", 0):][:args.get("limit")]
    return {key: part, "total": len(entries)}
