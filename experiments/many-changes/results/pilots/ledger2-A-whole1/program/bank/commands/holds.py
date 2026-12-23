"""Setting money aside."""
from ..errors import require
from ..fields import name, plain, whole
from ..money import book, require_funds, require_may_leave, spendable
from ..registry import command
from ..rules import changeable_account, require_allowed, require_open
from ..state import Hold


def _changeable_hold(state, args):
    number = args["hold"]
    require(type(number) is int and number in state.holds, "unknown_hold")
    found = state.holds[number]
    require_allowed(found.account, args["by"])
    return found


@command("hold", name("account"), whole("amount", 1))
def hold(state, args):
    account = changeable_account(state, args)
    require_funds(state, account, args["amount"])
    state.last_hold += 1
    state.holds[state.last_hold] = Hold(account, args["amount"])
    return {"hold": state.last_hold}


@command("release", plain("hold"))
def release(state, args):
    _changeable_hold(state, args)
    del state.holds[args["hold"]]
    return {}


@command("capture", plain("hold"))
def capture(state, args):
    found = _changeable_hold(state, args)
    require_may_leave(state, found.account, found.amount)
    del state.holds[args["hold"]]
    book(state, "capture", [(found.account, -found.amount)])
    return {"left": spendable(state, found.account)}


@command("holds", name("account"), reads=True, listing="holds")
def holds(state, args):
    account = state.find(args["account"])
    require_open(account)
    return {"holds": [
        {"hold": number, "amount": each.amount}
        for number, each in sorted(state.holds.items(), reverse=True)
        if each.account is account
    ]}


@command("available", name("account"), reads=True)
def available(state, args):
    account = state.find(args["account"])
    require_open(account)
    return {"available": spendable(state, account)}
