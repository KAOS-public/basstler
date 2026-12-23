"""Adding, joining, removing and listing rooms."""

from booker import changes, fields
from booker.errors import require
from booker.model import Room


def _add(state, room):
    require(room.name not in state.rooms, "exists")
    state.rooms[room.name] = room


def add_room(state, command):
    name = fields.new_room_name(command["room"])
    seats = fields.whole(command["seats"], least=1)
    _add(state, Room(name, seats))
    return {}


def _is_joined(state, name):
    return name in state.rooms and bool(state.rooms[name].parts)


def join(state, command):
    name = fields.new_room_name(command["room"])
    parts = tuple(dict.fromkeys(command["parts"]))
    require(len(parts) >= 2, "bad_value")
    require(not any(_is_joined(state, part) for part in parts), "bad_value")
    seats = sum(state.room(part).seats for part in parts)
    _add(state, Room(name, seats, parts))
    return {}


def _end_bookings(state, gone):
    """Started bookings vanish silently, the others are cancelled."""
    bookings = [b for b in state.bookings.values() if b.room in gone]
    for booking in bookings:
        if state.has_started(booking):
            del state.bookings[booking.number]
    changes.cancel(state, [b for b in bookings if not state.has_started(b)])


def _outside(table, gone):
    return {number: item for number, item in table.items() if item.room not in gone}


def remove_room(state, command):
    name = state.room(command["room"]).name
    gone = {name} | {r.name for r in state.rooms.values() if name in r.parts}
    _end_bookings(state, gone)
    state.waiting = _outside(state.waiting, gone)
    state.blocks = _outside(state.blocks, gone)
    for room in gone:
        del state.rooms[room]
    return {}


def set_gap(state, command):
    minutes = fields.whole(command["minutes"])
    room = state.room(command["room"])
    before, room.gap = room.gap, minutes
    return {"before": before}


def rooms(state, command):
    listed = [{"room": r.name, "seats": r.seats} for r in state.rooms_in_order()]
    return {"rooms": listed}
