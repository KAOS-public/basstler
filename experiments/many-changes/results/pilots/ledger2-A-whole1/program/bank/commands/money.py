"""Commands that change balances."""
from ..errors import require
from ..fields import RECEIVERS, name, whole
from ..money import (book, part_to_get, pay_out, require_may_leave, shares,
                     spendable, transfer)
from ..registry import command
from ..rules import (changeable_account, require_allowed, require_open,
                     transfer_parties)


@command("deposit", name("account"), whole("amount", 1))
def deposit(state, args):
    account = state.find(args["account"])
    require_open(account)
    book(state, "deposit", [(account, args["amount"])])
    return {"balance": account.balance}


@command("withdraw", name("account"), whole("amount", 1))
def withdraw(state, args):
    account = changeable_account(state, args)
    pay_out(state, "withdraw", account, args["amount"], [], "withdraw")
    return {"balance": account.balance, "left": spendable(state, account)}


@command("transfer", name("from"), name("to"), whole("amount", 1))
def transfer_money(state, args):
    sender, receiver = transfer_parties(state, args)
    transfer(state, sender, receiver, args["amount"])
    return {"left": spendable(state, sender)}


@command("split", name("from"), *RECEIVERS, whole("amount", 1))
def split(state, args):
    source = state.find(args["from"])
    receivers = [state.find(each) for each in args["names"]]
    everyone = [source, *receivers]
    require(len(set(everyone)) == len(everyone), "same_account")
    require_open(*everyone)
    require_allowed(source, args["by"])
    parts = shares(args["amount"], args["weights"])
    pay_out(state, "split", source, args["amount"],
            list(zip(receivers, parts)), "transfer")
    return {"shares": parts, "left": spendable(state, source)}


@command("interest", whole("rate", 1))
def interest(state, args):
    due = [(account, part_to_get(account.balance, args["rate"]))
           for account in state.listed()
           if not account.is_bank and account.balance > 0]
    paid = sum(amount for _, amount in due)
    if paid:
        require_may_leave(state, state.bank, paid)
    book(state, "interest", [(state.bank, -paid), *due])
    return {"paid": paid, "left": spendable(state, state.bank)}
