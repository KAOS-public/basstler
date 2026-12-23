"""Who may do what with an account."""
from .errors import require


def require_open(*accounts):
    require(not any(account.closed for account in accounts), "closed")


def require_allowed(account, by):
    require(account.owner is None or account.owner == by, "not_allowed")


def changeable_account(state, args):
    """The account `args` names, if `by` may change it."""
    account = state.find(args["account"])
    require_open(account)
    require_allowed(account, args["by"])
    return account


def changeable_customer_account(state, args):
    """Like `changeable_account`, for what cannot be done to the bank."""
    require(not state.find(args["account"]).is_bank, "reserved")
    return changeable_account(state, args)


def transfer_parties(state, args):
    """Sender and receiver of a transfer that `by` may give."""
    sender = state.find(args["from"])
    receiver = state.find(args["to"])
    require(sender is not receiver, "same_account")
    require_open(sender, receiver)
    require_allowed(sender, args["by"])
    return sender, receiver
