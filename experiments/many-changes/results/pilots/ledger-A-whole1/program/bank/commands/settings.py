"""Settings of one account and of the whole program."""

from bank.checks import (own_account, own_account_but_bank, require_covered,
                         require_whole)
from bank.registry import command


@command("freeze")
def freeze(state, cmd):
    own_account(state, cmd).frozen = True
    return {}


@command("unfreeze")
def unfreeze(state, cmd):
    own_account(state, cmd).frozen = False
    return {}


@command("set_limit")
def set_limit(state, cmd):
    require_whole(cmd["limit"], 0)
    account = own_account(state, cmd)
    # A minimum above 0 takes the place of the credit limit.
    if account.minimum == 0:
        require_covered(state, account, -cmd["limit"])
    account.limit = cmd["limit"]
    return {}


@command("set_minimum")
def set_minimum(state, cmd):
    require_whole(cmd["amount"], 0)
    account = own_account_but_bank(state, cmd)
    # 0 means no minimum, which an overdrawn account may have as well.
    if cmd["amount"] > 0:
        require_covered(state, account, cmd["amount"])
    account.minimum = cmd["amount"]
    return {}


@command("set_daily_limit")
def set_daily_limit(state, cmd):
    if cmd["amount"] is not None:
        require_whole(cmd["amount"], 0)
    own_account_but_bank(state, cmd).daily_limit = cmd["amount"]
    return {}


@command("set_owner")
def set_owner(state, cmd):
    own_account(state, cmd).owner = cmd["owner"]
    return {}


@command("set_fee")
def set_fee(state, cmd):
    require_whole(cmd["amount"], 0)
    state.fees[cmd["kind"]] = cmd["amount"]
    return {}
