"""Commands that only read."""
from dataclasses import asdict

from ..errors import require
from ..fields import name, plain
from ..money import day_totals
from ..registry import command


@command("balance", name("account"), reads=True)
def balance(state, args):
    return {"balance": state.find(args["account"]).balance}


@command("history", name("account"), reads=True, listing="entries")
def history(state, args):
    account = state.find(args["account"])
    return {"entries": [asdict(entry) for entry in account.entries]}


@command("audit", reads=True, listing="commands")
def audit(state, args):
    return {"commands": [raw["do"] for raw in state.log]}


@command("accounts", reads=True, listing="accounts")
def accounts(state, args):
    return {"accounts": [
        {"account": a.name, "balance": a.balance} for a in state.listed()
    ]}


@command("total", reads=True)
def total(state, args):
    return {"total": sum(a.balance for a in state.accounts.values())}


@command("summary", plain("day"), reads=True, listing="accounts")
def summary(state, args):
    day = args["day"]
    require(type(day) is int and 1 <= day <= state.day, "bad_day")
    return {"accounts": [
        {"account": a.name, **day_totals(a, day)} for a in state.listed()
    ]}
