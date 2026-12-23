OK = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


def move(send, start, end, booking=1, room="blue"):
    return send("move", booking=booking, room=room, start=start, end=end)
