"""Commands that move money."""

from bank.checks import (find_account, own_account, require_not_closed,
                         require_permission, require_whole)
from bank.errors import Refused
from bank.ledger import Move, fee_moves, post
from bank.model import name_order
from bank.registry import command


@command("deposit")
def deposit(state, cmd):
    require_whole(cmd["amount"], 1)
    account = find_account(state, cmd["account"])
    require_not_closed(account)
    post(state, [Move(account, cmd["amount"], "deposit")])
    return {"balance": account.balance}


@command("withdraw")
def withdraw(state, cmd):
    require_whole(cmd["amount"], 1)
    account = own_account(state, cmd)
    post(state, [Move(account, -cmd["amount"], "withdraw"),
                 *fee_moves(state, account, "withdraw")])
    return {"balance": account.balance}


def find_parties(state, source_name, target_names):
    """The paying and the receiving accounts, which must all differ."""
    names = [source_name, *target_names]
    source, *targets = [find_account(state, name) for name in names]
    if len(set(names)) != len(names):
        raise Refused("same_account")
    require_not_closed(source, *targets)
    return source, targets


def move_money(state, source, target, amount):
    post(state, [Move(source, -amount, "transfer"),
                 Move(target, amount, "transfer"),
                 *fee_moves(state, source, "transfer")])


@command("transfer")
def transfer(state, cmd):
    require_whole(cmd["amount"], 1)
    source, [target] = find_parties(state, cmd["from"], [cmd["to"]])
    require_permission(source, cmd)
    move_money(state, source, target, cmd["amount"])
    return {}


def split_by_weight(amount, weights):
    """Divide `amount` by weight into whole cents that add up to it."""
    total = sum(weights)
    shares = [amount * weight // total for weight in weights]
    lost = [amount * weight % total for weight in weights]
    # sorted() is stable: of equal losses the earlier one comes first.
    by_loss = sorted(range(len(weights)), key=lambda i: -lost[i])
    for i in by_loss[:amount - sum(shares)]:
        shares[i] += 1
    return shares


@command("split")
def split(state, cmd):
    amount, parts = cmd["amount"], cmd["to"]
    require_whole(amount, 1)
    for part in parts:
        require_whole(part["weight"], 1)
    source, targets = find_parties(
        state, cmd["from"], [part["account"] for part in parts])
    require_permission(source, cmd)
    shares = split_by_weight(amount, [part["weight"] for part in parts])
    post(state, [Move(source, -amount, "split"),
                 *(Move(t, share, "split") for t, share in zip(targets, shares)),
                 *fee_moves(state, source, "transfer")])
    return {"shares": shares}


def interest_on(balance, rate):
    """`rate` hundredths of a percent of `balance`, half a cent to even."""
    cents, rest = divmod(balance * rate, 10_000)
    round_up = rest > 5_000 or (rest == 5_000 and cents % 2 == 1)
    return cents + round_up


@command("interest")
def interest(state, cmd):
    require_whole(cmd["rate"], 1)
    receivers = sorted(
        (a for a in state.accounts.values()
         if not a.is_bank and not a.frozen and a.balance > 0),
        key=name_order)
    payments = [Move(a, interest_on(a.balance, cmd["rate"]), "interest")
                for a in receivers]
    paid = sum(move.amount for move in payments)
    post(state, [Move(state.bank, -paid, "interest"), *payments])
    return {"paid": paid}
