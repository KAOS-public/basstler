def run(tracker, do, item=1, **fields):
    """Send a command about one item and return the answer."""
    return tracker.handle({"do": do, "item": item, **fields})


def refused(code):
    """Return the answer to a refused command."""
    return {"ok": False, "error": code}
