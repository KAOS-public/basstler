"""What the tests of several files use to send commands."""

OK = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


def book(run, start, end, room="blue", person="ann"):
    return run("book", room=room, start=start, end=end, person=person)
