OK = {"ok": True}


def refused(text):
    return {"ok": False, "error": text}


def book(ask, start="2027-03-01", end="2027-03-02", room="r1", guest="Ann", **more):
    return ask("book", room=room, guest=guest, from_=start, to=end, **more)


def lines(ask, number=1):
    return [(line["text"], line["amount"]) for line in ask("bill", booking=number)["lines"]]
