"""Commands and answers that the cases share. Holds no statements."""

OK = {"ok": True}
UNDO = {"do": "undo"}


def batch(*commands):
    return {"do": "batch", "commands": list(commands)}


def done(*results):
    return {"ok": True, "results": list(results)}


def refused(code):
    return {"ok": False, "error": code}


ANN = {"do": "open", "account": "ann"}
BALANCE = {"do": "balance", "account": "ann"}


def deposit(amount, account="ann"):
    return {"do": "deposit", "account": account, "amount": amount}


def withdraw(amount, account="ann"):
    return {"do": "withdraw", "account": account, "amount": amount}


BOB = {"do": "open", "account": "bob"}


def transfer(amount, source="ann", target="bob"):
    return {"do": "transfer", "from": source, "to": target, "amount": amount}


def balance(account="ann"):
    return {"do": "balance", "account": account}


def history(account="ann", **more):
    return {"do": "history", "account": account, **more}


def entry(number, kind, amount, after, day=1):
    return {"number": number, "kind": kind, "amount": amount, "balance": after, "day": day}


def set_limit(limit, account="ann"):
    return {"do": "set_limit", "account": account, "limit": limit}


def set_minimum(amount, account="ann"):
    return {"do": "set_minimum", "account": account, "amount": amount}


def freeze(account="ann"):
    return {"do": "freeze", "account": account}


def unfreeze(account="ann"):
    return {"do": "unfreeze", "account": account}


def audit(**more):
    return {"do": "audit", **more}


def set_fee(rate, kind="withdraw"):
    return {"do": "set_fee", "kind": kind, "rate": rate}


def accounts(**more):
    return {"do": "accounts", **more}


def row(account, balance):
    return {"account": account, "balance": balance}


TOTAL = {"do": "total"}


def close(account="ann"):
    return {"do": "close", "account": account}


def hold(amount, account="ann"):
    return {"do": "hold", "account": account, "amount": amount}


def release(number=1):
    return {"do": "release", "hold": number}


def capture(number=1):
    return {"do": "capture", "hold": number}


def holds(account="ann", **more):
    return {"do": "holds", "account": account, **more}


def available(account="ann"):
    return {"do": "available", "account": account}


def interest(rate):
    return {"do": "interest", "rate": rate}


def paid(cents):
    return {"ok": True, "paid": cents, "left": None}


def held(number, amount):
    return {"hold": number, "amount": amount}


NEXT_DAY = {"do": "next_day"}


def daily_limit(amount, account="ann"):
    return {"do": "set_daily_limit", "account": account, "amount": amount}


def schedule(amount, day=2, source="ann", target="bob"):
    return {"do": "schedule", "from": source, "to": target, "amount": amount, "day": day}


def cancel(number=1):
    return {"do": "cancel_payment", "payment": number}


def payments(**more):
    return {"do": "payments", **more}


def planned_as(number, amount, day=2, source="ann", target="bob"):
    return {"payment": number, "from": source, "to": target, "amount": amount, "day": day}


def scheduled(number):
    return {"ok": True, "payment": number}


def new_day(number, *failed):
    return {"ok": True, "day": number, "failed": list(failed)}


def failure(number, code):
    return {"payment": number, "error": code}


def set_owner(owner="Ann Lee", account="ann"):
    return {"do": "set_owner", "account": account, "owner": owner}


def by(command, person="Ann Lee"):
    return {**command, "by": person}


def rename(name="anna", account="ann"):
    return {"do": "rename", "account": account, "name": name}


CAT = {"do": "open", "account": "cat"}


def split(amount, *to, source="ann"):
    """`to` holds pairs of account and weight."""
    receivers = [{"account": account, "weight": weight} for account, weight in to]
    return {"do": "split", "from": source, "to": receivers, "amount": amount}


def split_done(shares, left):
    return {"ok": True, "shares": shares, "left": left}


def summary(day=1, **more):
    return {"do": "summary", "day": day, **more}


def line(account, start=0, came_in=0, out=0, fees=0, end=0):
    return {"account": account, "start": start, "in": came_in, "out": out, "fees": fees, "end": end}


def told(*lines):
    return {"ok": True, "accounts": list(lines)}
