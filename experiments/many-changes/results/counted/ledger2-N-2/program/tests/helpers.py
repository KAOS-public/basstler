"""Short ways for tests to give commands."""

from commands import answer


def ask(bank, do, **fields):
    return answer(bank, {"do": do, **fields})


def ok(bank, do, **fields):
    reply = ask(bank, do, **fields)
    assert reply.pop("ok") is True, reply
    return reply


def refused(code):
    return {"ok": False, "error": code}
