"""The two shapes an answer can have, and the shape of a command inside a batch."""


def ok(**values):
    return {"ok": True, **values}


def refused(code):
    return {"ok": False, "error": code}


def command(do, **values):
    return {"do": do, **values}
