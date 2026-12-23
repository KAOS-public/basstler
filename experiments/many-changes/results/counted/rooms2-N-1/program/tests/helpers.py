"""What tests share to talk to a store."""
from commands import answer

OK = {"ok": True}


def send(store, do, **fields):
    return answer(store, {"do": do, **fields})


def book(store, room, start, end, person="ann", **fields):
    return send(store, "book", room=room, start=start, end=end,
                person=person, **fields)


def refused(code):
    return {"ok": False, "error": code}
