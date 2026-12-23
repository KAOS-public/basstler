"""Setting money aside."""

from bank.checks import (find_numbered, own_account, require_covered,
                         require_permission, require_whole)
from bank.ledger import Move, post
from bank.model import Hold
from bank.registry import command


@command("hold")
def hold(state, cmd):
    require_whole(cmd["amount"], 1)
    account = own_account(state, cmd)
    require_covered(state, account, account.floor, taken=cmd["amount"])
    number = next(state.hold_numbers)
    state.holds[number] = Hold(account, cmd["amount"])
    return {"hold": number}


def own_hold(state, cmd):
    # Its account is open: an account with a hold cannot be closed.
    found = find_numbered(state.holds, cmd["hold"], "unknown_hold")
    require_permission(found.account, cmd)
    return found


@command("release")
def release(state, cmd):
    own_hold(state, cmd)
    del state.holds[cmd["hold"]]
    return {}


@command("capture")
def capture(state, cmd):
    found = own_hold(state, cmd)
    post(state, [Move(found.account, -found.amount, "capture")],
         freed=found.amount)
    del state.holds[cmd["hold"]]
    return {}
