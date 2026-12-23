"""Settings of accounts and of the program."""
from ..errors import require
from ..fields import name, optional_name, optional_whole, plain, whole
from ..money import held
from ..registry import command
from ..rules import changeable_account, changeable_customer_account


def _replace(account, attribute, value):
    """Sets a setting of an account and answers with the old value."""
    before = getattr(account, attribute)
    setattr(account, attribute, value)
    return {"before": before}


@command("freeze", name("account"))
def freeze(state, args):
    changeable_account(state, args).frozen = True
    return {}


@command("unfreeze", name("account"))
def unfreeze(state, args):
    changeable_account(state, args).frozen = False
    return {}


@command("set_limit", name("account"), whole("limit", 0))
def set_limit(state, args):
    account = changeable_account(state, args)
    lowest = held(state, account) - args["limit"]
    require(account.is_bank or account.balance >= lowest, "insufficient")
    return _replace(account, "limit", args["limit"])


@command("set_minimum", name("account"), whole("amount", 0))
def set_minimum(state, args):
    account = changeable_customer_account(state, args)
    amount = args["amount"]
    free = account.balance - held(state, account)
    require(amount == 0 or free >= amount, "insufficient")
    return _replace(account, "minimum", amount)


@command("set_daily_limit", name("account"), optional_whole("amount", 0))
def set_daily_limit(state, args):
    account = changeable_customer_account(state, args)
    return _replace(account, "daily_limit", args["amount"])


@command("set_owner", name("account"), optional_name("owner"))
def set_owner(state, args):
    account = changeable_account(state, args)
    return _replace(account, "owner", args["owner"])


@command("set_fee", plain("kind"), whole("rate", 0))
def set_fee(state, args):
    before = state.fees[args["kind"]]
    state.fees[args["kind"]] = args["rate"]
    return {"before": before}
