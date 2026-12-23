"""Shared by the test files."""


def refused(code):
    return {"ok": False, "error": code}


def pay(send, amount, source="ann", target="bob"):
    return send("transfer", **{"from": source, "to": target, "amount": amount})
