"""What each command does: check its values, act on the schedule, name the fields of the answer."""

from errors import Refused
from schedule import DAY


def check_whole(value, least):
    """Refuse anything but a JSON integer of at least `least`; `true` and `false` are not integers."""
    if type(value) is not int or value < least:
        raise Refused("bad_value")


def check_times(start, end):
    check_whole(start, 0)
    check_whole(end, start + 1)


def set_hours(schedule, command):
    opening, closing = command.get("open"), command.get("close")
    check_times(opening, closing)
    if closing > DAY:
        raise Refused("bad_value")
    schedule.set_hours(opening, closing)
    return {}


def set_gap(schedule, command):
    minutes = command.get("minutes")
    check_whole(minutes, 0)
    schedule.set_gap(command["room"], minutes)
    return {}


def set_quota(schedule, command):
    minutes = command.get("minutes", -1)  # `null` lifts the limit, but a missing field is refused
    if minutes is not None:
        check_whole(minutes, 0)
    schedule.set_quota(command["person"], minutes)
    return {}


def add_room(schedule, command):
    seats = command.get("seats")
    check_whole(seats, 1)
    schedule.add_room(command["room"], seats)
    return {}


def remove_room(schedule, command):
    schedule.remove_room(command["room"])
    return {}


def check_request(command):
    """Check the values of a command that asks for a new booking and return how many people it is for."""
    check_times(command["start"], command["end"])
    people = command.get("people", 1)
    check_whole(people, 1)
    return people


def book(schedule, command):
    people = check_request(command)
    request = (command["room"], command["start"], command["end"], command["person"], people)
    if command.get("wait") is True:
        kind, number = schedule.book_or_wait(*request)
        return {kind: number}
    return {"booking": schedule.book(*request)}


def waiting(schedule, command):
    found = schedule.waiting(command["room"])
    fields = [{"waiting": r.number, "start": r.start, "end": r.end, "person": r.person, "people": r.people} for r in found]
    return {"waiting": fields}


def cancel_waiting(schedule, command):
    schedule.cancel_waiting(command.get("waiting"))
    return {}


def book_series(schedule, command):
    people = check_request(command)
    every, times = command.get("every"), command.get("times")
    check_whole(every, 1)
    check_whole(times, 1)
    series, numbers = schedule.book_series(
        command["room"], command["start"], command["end"], command["person"], people, every=every, times=times
    )
    return {"series": series, "bookings": numbers}


def cancel_series(schedule, command):
    return {"cancelled": schedule.cancel_series(command.get("series"))}


def cancel(schedule, command):
    schedule.cancel(command["booking"])
    return {}


def move(schedule, command):
    check_times(command["start"], command["end"])
    schedule.move(command["booking"], command["room"], command["start"], command["end"])
    return {}


def block(schedule, command):
    check_times(command["start"], command["end"])
    return {"block": schedule.block(command["room"], command["start"], command["end"])}


def unblock(schedule, command):
    schedule.unblock(command.get("block"))
    return {}


def bookings(schedule, command):
    found = schedule.bookings(command["room"])
    fields = [{"booking": b.number, "start": b.start, "end": b.end, "person": b.person, "people": b.people} for b in found]
    return {"bookings": fields}


def free(schedule, command):
    day = command.get("day")
    check_whole(day, 0)
    found = schedule.free(command["room"], day)
    return {"free": [{"start": start, "end": end} for start, end in found]}


def messages(schedule, command):
    found = schedule.messages(command["person"])
    fields = [{"kind": kind, "booking": b.number, "room": b.room, "start": b.start, "end": b.end} for kind, b in found]
    return {"messages": fields}


def rooms(schedule, command):
    return {"rooms": [{"room": room, "seats": seats} for room, seats in schedule.rooms()]}


COMMANDS = {"add_room": add_room, "book": book, "cancel": cancel, "move": move, "bookings": bookings, "rooms": rooms, "set_hours": set_hours, "set_gap": set_gap, "free": free, "messages": messages, "book_series": book_series, "cancel_series": cancel_series, "set_quota": set_quota, "waiting": waiting, "cancel_waiting": cancel_waiting, "block": block, "unblock": unblock, "remove_room": remove_room}


def answer(schedule, command):
    """Carry out one command and return its answer."""
    name = command["do"]
    try:
        if not isinstance(name, str) or name not in COMMANDS:
            raise Refused("unknown_command")
        fields = COMMANDS[name](schedule, command)
        schedule.serve_waiting()  # after every accepted command
        schedule.deliver()
        return {"ok": True, **fields}
    except Refused as refusal:
        return {"ok": False, "error": refusal.code}
