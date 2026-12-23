"""The two kinds of answers."""


def ok(result):
    return {"ok": result}


def error(code, **details):
    return {"error": code, **details}
