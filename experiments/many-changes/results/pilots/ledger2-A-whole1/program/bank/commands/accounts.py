"""Opening, closing and renaming accounts."""
from ..errors import require
from ..fields import name
from ..money import held
from ..registry import command
from ..rules import changeable_account, require_allowed, require_open
from ..state import Account


@command("open", name("account"))
def open_account(state, args):
    new = args["account"]
    require(new not in state.accounts, "exists")
    state.accounts[new] = Account(new)
    return {}


@command("close", name("account"))
def close(state, args):
    require(not state.find(args["account"]).is_bank, "reserved")
    account = changeable_account(state, args)
    in_use = account.balance or account.minimum or held(state, account)
    require(not in_use, "not_empty")
    account.closed = True
    _drop_plans(state, account)
    return {}


def _drop_plans(state, account):
    """Ends whatever is planned for later with this account."""
    state.payments = {
        number: p for number, p in state.payments.items()
        if account not in (p.sender, p.receiver)
    }


@command("rename", name("account"), name("name"))
def rename(state, args):
    account = state.find(args["account"])
    new = args["name"]
    require(new not in state.accounts, "exists")
    require(not account.is_bank, "reserved")
    require_open(account)
    require_allowed(account, args["by"])
    del state.accounts[account.name]
    account.name = new
    state.accounts[new] = account
    return {}
