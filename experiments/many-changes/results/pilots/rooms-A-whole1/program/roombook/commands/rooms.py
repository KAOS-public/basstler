"""Commands about rooms and the hours in which they can be used."""
from dataclasses import replace

from roombook import values
from roombook.errors import refuse_if
from roombook.model import Room
from roombook.timeline import DAY


def add_room(state, command):
    seats = values.whole(command["seats"], at_least=1)
    refuse_if(command["room"] in state.rooms, "exists")
    state.rooms[command["room"]] = Room(command["room"], seats)


def join(state, command):
    parts = tuple(dict.fromkeys(command["parts"]))
    values.require(len(parts) >= 2)
    values.require(not any(
        part in state.rooms and state.rooms[part].is_joined for part in parts
    ))
    seats = sum(state.room(part).seats for part in parts)
    refuse_if(command["room"] in state.rooms, "exists")
    state.rooms[command["room"]] = Room(command["room"], seats, parts)


def remove_room(state, command):
    name = state.room(command["room"]).name
    doomed = {name} | {
        room.name for room in state.rooms.values() if name in room.parts
    }
    _remove_bookings(state, doomed)
    for kept in (state.waiting, state.blocks):
        for number in [n for n, item in kept.items() if item.room in doomed]:
            del kept[number]
    for room in doomed:
        del state.rooms[room]


def rooms(state, command):
    return {"rooms": [
        {"room": room.name, "seats": room.seats} for room in state.sorted_rooms()
    ]}


def set_gap(state, command):
    minutes = values.whole(command["minutes"])
    room = state.room(command["room"])
    state.rooms[room.name] = replace(room, gap=minutes)


def set_hours(state, command):
    open_ = values.whole(command["open"])
    close = values.whole(command["close"], at_least=open_ + 1)
    values.require(close <= DAY)
    state.hours = (open_, close)


def _remove_bookings(state, room_names):
    """Cancel the bookings of the rooms; those that have started vanish silently."""
    doomed = [b for b in state.bookings.values() if b.room in room_names]
    state.cancel_bookings(b for b in doomed if not state.has_started(b))
    for booking in doomed:
        state.bookings.pop(booking.number, None)
