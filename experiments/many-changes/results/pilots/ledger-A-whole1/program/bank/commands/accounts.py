"""Opening, closing and renaming accounts."""

from bank.checks import (find_account, own_account_but_bank, require_free_name,
                         require_not_bank, require_not_closed,
                         require_permission)
from bank.errors import Refused
from bank.model import Account
from bank.registry import command


@command("open")
def open_account(state, cmd):
    name = cmd["account"]
    require_free_name(state, name)
    state.accounts[name] = Account(name)
    return {}


@command("close")
def close(state, cmd):
    account = own_account_but_bank(state, cmd)
    # A minimum above 0 keeps the balance above 0, so it needs no own check.
    if account.balance != 0 or state.held(account):
        raise Refused("not_empty")
    account.closed = True
    return {}


@command("rename")
def rename(state, cmd):
    account = find_account(state, cmd["account"])
    require_free_name(state, cmd["name"])
    require_not_bank(account)
    require_not_closed(account)
    require_permission(account, cmd)
    del state.accounts[account.name]
    account.name = cmd["name"]
    state.accounts[account.name] = account
    return {}
