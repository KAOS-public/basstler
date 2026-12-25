from __future__ import annotations

STATE = {"count": 0}


def number():
    return 3.0


def truth():
    return True


def numbers():
    yield from [1, 3]


def adder():
    return lambda number: number + 2


def nested():
    value = 2
    for _ in range(40):
        value = [value]
    return value


def remember():
    STATE["count"] += 2


def stamp():
    return "sent at 2026-01-02 03:04:05.654321"


def put_one(items):
    items.append(1.0)
