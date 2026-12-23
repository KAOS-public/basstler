"""The only place where balances change."""

from collections import Counter
from dataclasses import dataclass

from bank.checks import require_covered
from bank.errors import Refused
from bank.model import Account, Entry


@dataclass(frozen=True)
class Move:
    account: Account
    amount: int  # negative when money leaves
    kind: str


def fee_moves(state, payer, kind):
    """The moves that charge the fee of a `kind` command to `payer`."""
    if payer.is_bank:
        return []
    fee = state.fees[kind]
    return [Move(payer, -fee, "fee"), Move(state.bank, fee, "fee")]


def post(state, moves, freed=0):
    """Carry out all moves and record them, or refuse and change nothing.

    `freed` is the money of a hold that ends with these moves.
    """
    moves = [move for move in moves if move.amount != 0]
    _require_not_frozen(moves)
    _require_within_daily_limits(state, moves)
    _require_funds(state, moves, freed)
    for move in moves:
        _record(state, move)


def _require_not_frozen(moves):
    if any(move.account.frozen for move in moves):
        raise Refused("frozen")


def _require_within_daily_limits(state, moves):
    leaving = Counter()
    for move in moves:
        if move.amount < 0 and move.kind != "fee":
            leaving[move.account] -= move.amount
    for account, amount in leaving.items():
        limit = account.daily_limit
        if limit is not None and account.left_on(state.day) + amount > limit:
            raise Refused("over_daily_limit")


def _require_funds(state, moves, freed):
    change = Counter()
    for move in moves:
        change[move.account] += move.amount
    for account, amount in change.items():
        if amount < 0:
            require_covered(state, account, account.floor, freed, taken=-amount)


def _record(state, move):
    account = move.account
    account.balance += move.amount
    account.history.append(Entry(
        next(state.entry_numbers), state.day, move.kind, move.amount,
        account.balance,
    ))
