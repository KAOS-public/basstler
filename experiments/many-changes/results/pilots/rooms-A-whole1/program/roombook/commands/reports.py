"""Commands that only look: free times, usage and the day plan."""
from roombook import values
from roombook.errors import refuse_if
from roombook.rules import free_stretches
from roombook.timeline import day_of, week_of


def free(state, command):
    day = values.whole(command["day"])
    room = state.room(command["room"])
    return {"free": [
        {"start": start, "end": end}
        for start, end in free_stretches(state, room.name, day)
    ]}


def find(state, command):
    people = values.whole(command["people"], at_least=1)
    minutes = values.whole(command["minutes"], at_least=1)
    day = values.whole(command["day"])
    # In the order of lists of rooms, so that min() keeps the first of equals.
    candidates = [
        (start, room.name)
        for room in state.sorted_rooms() if room.seats >= people
        for start, end in free_stretches(state, room.name, day)
        if end - start >= minutes
    ]
    refuse_if(not candidates, "nothing_free")
    start, name = min(candidates, key=lambda candidate: candidate[0])
    return {"room": name, "start": start}


def usage(state, command):
    week = values.whole(command["week"])
    booked = dict.fromkeys(state.rooms, 0)
    for booking in state.bookings.values():
        if week_of(booking.start) == week:
            # The room itself and, for a joined room, each of its parts.
            for name in {booking.room, *state.rooms[booking.room].parts}:
                booked[name] += booking.minutes
    return {"rooms": [
        {"room": room.name, "minutes": booked[room.name]}
        for room in state.sorted_rooms()
    ]}


def plan(state, command):
    day = values.whole(command["day"])
    position = {room.name: i for i, room in enumerate(state.sorted_rooms())}
    listed = sorted(
        (b for b in state.bookings.values() if day_of(b.start) == day),
        key=lambda booking: (booking.start, position[booking.room]),
    )
    return {"bookings": [
        {"booking": b.number, "room": b.room, "start": b.start, "end": b.end,
         "person": b.person, "people": b.people, "confirmed": b.confirmed}
        for b in listed
    ]}
