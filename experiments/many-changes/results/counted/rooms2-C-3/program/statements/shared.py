"""Commands and answers that the statement files share; no statements here."""

ADD = {"do": "add_room", "room": "blue", "seats": 8}
BOOK = {"do": "book", "room": "blue", "start": 540, "end": 600, "person": "ann"}
CANCEL = {"do": "cancel", "booking": 1}
LIST = {"do": "bookings", "room": "blue"}
ROOMS = {"do": "rooms"}
USAGE = {"do": "usage", "week": 0}
PLAN = {"do": "plan", "day": 0}
FREE = {"do": "free", "room": "blue", "day": 0}
HOURS = {"do": "set_hours", "open": 480, "close": 1080}
OK = {"ok": True}
GAP = {"do": "set_gap", "room": "blue", "minutes": 15}
SERIES = {**BOOK, "do": "book_series", "every": 7, "times": 3}
QUOTA = {"do": "set_quota", "person": "ann", "minutes": 300}
CANCEL_SERIES = {"do": "cancel_series", "series": 1}
MOVE = {"do": "move", "booking": 1, "room": "blue", "start": 600, "end": 660}
WAIT = {**BOOK, "wait": True}
WAITING = {"do": "waiting", "room": "blue"}
CANCEL_WAITING = {"do": "cancel_waiting", "waiting": 1}
BLOCK = {"do": "block", "room": "blue", "start": 600, "end": 720}
UNBLOCK = {"do": "unblock", "block": 1}
BLOCKS = {"do": "blocks", "room": "blue"}
FIND = {"do": "find", "people": 4, "minutes": 60, "day": 0}


def found(start, room="blue"):
    return {"ok": True, "room": room, "start": start}


def closed(number):
    return {"ok": True, "block": number}


def shut(number, start=600, end=720):
    return {"block": number, "start": start, "end": end}


def waits(number):
    return {"ok": True, "waiting": number}


def request(number, start=540, end=600, person="ann", people=1):
    return {"waiting": number, "start": start, "end": end, "person": person, "people": people}


def booked(number, minutes=60):
    return {"ok": True, "booking": number, "minutes": minutes}


def made(series, numbers, minutes):
    return {"ok": True, "series": series, "bookings": numbers, "minutes": minutes}


def refused(code):
    return {"ok": False, "error": code}
RED = {**ADD, "room": "red"}
JOIN = {"do": "join", "room": "hall", "parts": ["blue", "red"]}
JOINED = [ADD, RED, JOIN]
SWAP = {"do": "swap", "first": 1, "second": 2}


def at(time):
    return {"do": "now", "time": time}
CONFIRM = {"do": "confirm", "booking": 1}
IN_TIME = {"do": "set_confirm", "minutes": 120}


def used(*rooms):
    """The answer of `usage`, from (room, minutes) pairs."""
    return {"ok": True, "rooms": [{"room": room, "minutes": minutes} for room, minutes in rooms]}
RENAME = {"do": "rename_person", "person": "ann", "name": "anna"}


def planned(number, room="blue", start=540, end=600, person="ann", people=1, confirmed=False):
    """A booking as `plan` lists it."""
    return {"booking": number, "room": room, "start": start, "end": end, "person": person, "people": people,
            "confirmed": confirmed}
