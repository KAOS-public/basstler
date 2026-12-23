"""Commands that only read."""

from bank.checks import find_account, require_not_closed, require_whole
from bank.errors import Refused
from bank.registry import command


@command("balance", reads_only=True)
def balance(state, cmd):
    return {"balance": find_account(state, cmd["account"]).balance}


@command("history", reads_only=True)
def history(state, cmd):
    account = find_account(state, cmd["account"])
    return {"entries": [vars(entry).copy() for entry in account.history]}


@command("available", reads_only=True)
def available(state, cmd):
    account = find_account(state, cmd["account"])
    require_not_closed(account)
    return {"available": state.available(account)}


@command("audit", reads_only=True)
def audit(state, cmd):
    return {"commands": [accepted["do"] for accepted in state.log]}


@command("accounts", reads_only=True)
def accounts(state, cmd):
    return {"accounts": [{"account": a.name, "balance": a.balance}
                         for a in state.listed_accounts()]}


@command("total", reads_only=True)
def total(state, cmd):
    return {"total": sum(a.balance for a in state.accounts.values())}


def day_summary(account, day):
    start = sum(e.amount for e in account.history if e.day < day)
    entries = [e for e in account.history if e.day == day]
    paid = [e for e in entries if e.amount < 0]
    return {
        "account": account.name,
        "start": start,
        "in": sum(e.amount for e in entries if e.amount > 0),
        "out": -sum(e.amount for e in paid if e.kind != "fee"),
        "fees": -sum(e.amount for e in paid if e.kind == "fee"),
        "end": start + sum(e.amount for e in entries),
    }


@command("summary", reads_only=True)
def summary(state, cmd):
    require_whole(cmd["day"], 1, "bad_day")
    if cmd["day"] > state.day:
        raise Refused("bad_day")
    return {"accounts": [day_summary(a, cmd["day"])
                         for a in state.listed_accounts()]}
