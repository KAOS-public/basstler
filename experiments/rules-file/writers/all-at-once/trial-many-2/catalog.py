"""Rooms, guests, seasons and extras: what is on offer and who comes."""
from model import Extra, Guest, Refused, Room, Season, name_key


def room_entry(house, room_id):
    room = house.rooms[room_id]
    return {"room": room_id, "beds": room.beds, "price": room.price}


def add_room(house, args):
    if args["room"] in house.rooms:
        raise Refused("room exists")
    house.rooms[args["room"]] = Room(args["beds"], args["price"])
    return {}


def list_rooms(house, args):
    return {"rooms": [room_entry(house, room_id) for room_id in sorted(house.rooms)]}


def set_price(house, args):
    house.room(args["room"]).price = args["price"]
    return {}


def register(house, name):
    """The guest of that name, registered first if new."""
    return house.guests.setdefault(name_key(name), Guest(name))


def set_guest(house, args):
    register(house, args["guest"]).phone = args.get("phone")
    return {}


def list_guests(house, args):
    guests = [house.guests[key] for key in sorted(house.guests)]
    return {"guests": [{"guest": g.name, "phone": g.phone} for g in guests]}


def set_season(house, args):
    first, last = args["from"], args["to"]
    if last < first:
        raise Refused("no days")
    key = name_key(args["name"])
    if any(other != key and s.first <= last and first <= s.last
           for other, s in house.seasons.items()):
        raise Refused("season overlap")
    name = house.seasons[key].name if key in house.seasons else args["name"]
    house.seasons[key] = Season(name, first, last, args["percent"])
    return {}


def list_seasons(house, args):
    seasons = sorted(house.seasons.values(), key=lambda s: s.first)
    return {"seasons": [{"name": s.name, "from": s.first.isoformat(),
                         "to": s.last.isoformat(), "percent": s.percent} for s in seasons]}


def set_extra(house, args):
    extra = house.extras.setdefault(name_key(args["name"]), Extra(args["name"], 0))
    extra.price = args["price"]
    return {}


def list_extras(house, args):
    extras = [house.extras[key] for key in sorted(house.extras)]
    return {"extras": [{"name": e.name, "price": e.price} for e in extras]}
