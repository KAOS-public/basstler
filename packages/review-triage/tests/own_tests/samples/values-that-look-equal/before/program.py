from __future__ import annotations

STATE = {"count": 0}


def number():
    return 3


def truth():
    return 1


def numbers():
    yield from [1, 2]


def adder():
    return lambda number: number + 1


def nested():
    value = 1
    for _ in range(40):
        value = [value]
    return value


def remember():
    STATE["count"] += 1


def stamp():
    return "made at 2026-01-02 03:04:05.123456"


def put_one(items):
    items.append(1)
