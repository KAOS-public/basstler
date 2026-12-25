"""Closures, free rooms and the sheet for the day."""
from catalog import room_entry
from model import CANCELLED, ONE_DAY, Refused, check_has_nights

SHEET_FIELDS = ("booking", "room", "guest", "persons", "status")


def close_room(house, args):
    room_id, start, end = args["room"], args["from"], args["to"]
    house.room(room_id)
    check_has_nights(start, end)
    if house.is_occupied(room_id, start, end):
        raise Refused("room taken")
    if house.is_closed(room_id, start, end):
        raise Refused("room closed")
    house.closures.append((room_id, start, end))
    return {}


def open_room(house, args):
    house.room(args["room"])
    for closure in house.closures:
        if closure[:2] == (args["room"], args["from"]):
            house.closures.remove(closure)
            return {}
    raise Refused("not closed")


def list_closures(house, args):
    return {"closures": [{"room": room, "from": start.isoformat(), "to": end.isoformat()}
                         for room, start, end in sorted(house.closures)]}


def free_room_ids(house, start, end):
    return [room_id for room_id in sorted(house.rooms)
            if not house.is_occupied(room_id, start, end)
            and not house.is_closed(room_id, start, end)]


def free_rooms(house, args):
    start, end = args["from"], args["to"]
    check_has_nights(start, end)
    persons = args.get("persons", 1)
    return {"rooms": [room_entry(house, room_id)
                      for room_id in free_room_ids(house, start, end)
                      if house.rooms[room_id].beds >= persons]}


def sheet_entry(house, booking):
    values = (booking.number, booking.room, house.guests[booking.guest].name,
              booking.persons, booking.status)
    return dict(zip(SHEET_FIELDS, values))


def day_sheet(house, args):
    day = args["date"]
    active = [b for b in house.bookings_by_arrival() if b.status != CANCELLED]
    groups = {
        "arrivals": [b for b in active if b.start == day],
        "departures": [b for b in active if b.end == day],
        "staying": [b for b in active if b.start < day < b.end],
    }
    sheet = {key: [sheet_entry(house, b) for b in group] for key, group in groups.items()}
    sheet["free"] = len(free_room_ids(house, day, day + ONE_DAY))
    return sheet
