"""Checks shared by commands. Each one raises Refused."""

from bank.errors import Refused


def require_whole(value, least, code="bad_amount"):
    # type() rather than isinstance(): JSON true is not a number.
    if type(value) is not int or value < least:
        raise Refused(code)


def find_account(state, name):
    if name not in state.accounts:
        raise Refused("unknown_account")
    return state.accounts[name]


def find_numbered(items, number, code):
    """Look up a hold or a payment by its number."""
    if type(number) is not int or number not in items:
        raise Refused(code)
    return items[number]


def require_free_name(state, name):
    if name in state.accounts:
        raise Refused("exists")


def require_not_bank(account):
    if account.is_bank:
        raise Refused("reserved")


def require_not_closed(*accounts):
    if any(account.closed for account in accounts):
        raise Refused("closed")


def require_permission(account, command):
    if account.owner is not None and command.get("by") != account.owner:
        raise Refused("not_allowed")


def own_account(state, command):
    """The open account that the command takes from or changes."""
    account = find_account(state, command["account"])
    require_not_closed(account)
    require_permission(account, command)
    return account


def own_account_but_bank(state, command):
    """Like own_account, for commands that are reserved for the bank."""
    account = find_account(state, command["account"])
    require_not_bank(account)
    return own_account(state, command)


def require_covered(state, account, floor, freed=0, taken=0):
    """The account must stay at `floor` or above once `taken` is gone.

    Money on hold counts as gone, except the `freed` cents of an ending hold.
    """
    left = account.balance - state.held(account) + freed - taken
    if not account.is_bank and left < floor:
        raise Refused("insufficient")
