"""Turns one request object into one answer object.

Errors are found in the required order: the command (for `set_fee` also the
`kind` of command), then its names, then its other values (amount, limit, rate,
`owner`, `first`; `day` after `amount`), and last whatever the bank itself refuses. A
`hold` that is not a whole number is that of no hold: `unknown_hold`; likewise a
`payment`: `unknown_payment`. A `day` that is not a whole number is a `bad_day`.
The accounts listed in `to` of a `split` are names like any other, its weights
values like any other.

A command that only the owner of an account may give is marked `asks_owner`; its
action gets the `by` of the request as its last argument. Every command can
carry `by`; the others pay no heed to it.

A command that only reads is marked `only_reads`. Every other command that is
accepted is noted, for `audit` and `undo`; the exception is `undo` itself,
which is marked `takes_back`.

A `batch` finds its own error first, `bad_command`. Then each of its commands
is handled like a request of its own, one after the other, except that it is
not noted: the batch as a whole is.

A command that only reads and answers with a list names it in `list_field`;
such a request can carry `first` to get only that many entries of the list.
"""

from copy import deepcopy
from functools import partial
from typing import Callable, NamedTuple

from bank import Bank
from errors import Refused
from fields import (
    checked_amount,
    checked_daily_limit,
    checked_day,
    checked_fee_kind,
    checked_hold_number,
    checked_interest_rate,
    checked_limit,
    checked_owner,
    checked_payment_number,
    checked_rate,
    checked_receivers,
    checked_weights,
    clean_name,
    given_by,
)


class Field(NamedTuple):
    """A value of a request other than a name, and the check it has to pass."""

    field: str
    check: Callable


FEE_KIND = Field("kind", checked_fee_kind)
AMOUNT = Field("amount", checked_amount)
LIMIT = Field("limit", checked_limit)
DAILY_LIMIT = Field("amount", checked_daily_limit)
MINIMUM = Field("amount", checked_limit)
RATE = Field("rate", checked_rate)
INTEREST_RATE = Field("rate", checked_interest_rate)
HOLD = Field("hold", checked_hold_number)
DAY = Field("day", checked_day)
PAYMENT = Field("payment", checked_payment_number)
OWNER = Field("owner", checked_owner)
RECEIVERS = Field("to", checked_receivers)
WEIGHTS = Field("to", checked_weights)

NOT_IN_A_BATCH = ("batch", "undo")


def checked_batch(requests):
    """The steps of a batch: one for each of its requests, in order."""
    if any(request["do"] in NOT_IN_A_BATCH for request in requests):
        raise Refused("bad_command")
    # A deep copy, as `undo` may run the step again later.
    return tuple(partial(run_step, deepcopy(request)) for request in requests)


def run_step(request, bank):
    _, _, reply = perform(bank, request)
    return reply


BATCH = Field("commands", checked_batch)


class Command(NamedTuple):
    action: Callable
    names: tuple = ()
    kind: Field | None = None
    name_list: Field | None = None
    values: tuple = ()
    batch: Field | None = None
    list_field: str | None = None
    only_reads: bool = False
    takes_back: bool = False
    asks_owner: bool = False

    @property
    def is_noted(self):
        return not (self.only_reads or self.takes_back)


COMMANDS = {
    "open": Command(Bank.open, names=("account",)),
    "rename": Command(Bank.rename, names=("account", "name"), asks_owner=True),
    "deposit": Command(Bank.deposit, names=("account",), values=(AMOUNT,)),
    "withdraw": Command(
        Bank.withdraw, names=("account",), values=(AMOUNT,), asks_owner=True,
    ),
    "balance": Command(Bank.balance, names=("account",), only_reads=True),
    "transfer": Command(
        Bank.transfer, names=("from", "to"), values=(AMOUNT,), asks_owner=True,
    ),
    "split": Command(
        Bank.split,
        names=("from",),
        name_list=RECEIVERS,
        values=(AMOUNT, WEIGHTS),
        asks_owner=True,
    ),
    "schedule": Command(
        Bank.schedule, names=("from", "to"), values=(AMOUNT, DAY), asks_owner=True,
    ),
    "cancel_payment": Command(Bank.cancel_payment, values=(PAYMENT,), asks_owner=True),
    "payments": Command(Bank.payments, list_field="payments", only_reads=True),
    "hold": Command(Bank.hold, names=("account",), values=(AMOUNT,), asks_owner=True),
    "release": Command(Bank.release, values=(HOLD,), asks_owner=True),
    "capture": Command(Bank.capture, values=(HOLD,), asks_owner=True),
    "holds": Command(
        Bank.holds, names=("account",), list_field="holds", only_reads=True
    ),
    "available": Command(Bank.available, names=("account",), only_reads=True),
    "freeze": Command(Bank.freeze, names=("account",), asks_owner=True),
    "unfreeze": Command(Bank.unfreeze, names=("account",), asks_owner=True),
    "close": Command(Bank.close, names=("account",), asks_owner=True),
    "set_limit": Command(
        Bank.set_limit, names=("account",), values=(LIMIT,), asks_owner=True,
    ),
    "set_minimum": Command(
        Bank.set_minimum, names=("account",), values=(MINIMUM,), asks_owner=True,
    ),
    "set_daily_limit": Command(
        Bank.set_daily_limit,
        names=("account",),
        values=(DAILY_LIMIT,),
        asks_owner=True,
    ),
    "set_owner": Command(
        Bank.set_owner, names=("account",), values=(OWNER,), asks_owner=True
    ),
    "next_day": Command(Bank.next_day),
    "set_fee": Command(Bank.set_fee, kind=FEE_KIND, values=(RATE,)),
    "interest": Command(Bank.interest, values=(INTEREST_RATE,)),
    "history": Command(
        Bank.history, names=("account",), list_field="entries", only_reads=True
    ),
    "accounts": Command(Bank.accounts, list_field="accounts", only_reads=True),
    "total": Command(Bank.total, only_reads=True),
    "summary": Command(
        Bank.summary, values=(DAY,), list_field="accounts", only_reads=True
    ),
    "audit": Command(Bank.audit, list_field="commands", only_reads=True),
    "undo": Command(Bank.undo, takes_back=True),
    "batch": Command(Bank.batch, batch=BATCH),
}


def find_command(do):
    # A `do` that is not text (a list, say) cannot be looked up in a dict.
    if not isinstance(do, str) or do not in COMMANDS:
        raise Refused("unknown_command")
    return COMMANDS[do]


def read_arguments(command, request):
    """The values for the action, in the order of its parameters."""
    arguments = [clean_name(request[field]) for field in command.names]
    others = (command.kind, command.name_list, *command.values, command.batch)
    for value in others:
        if value is not None:
            arguments.append(value.check(request[value.field]))
    if command.asks_owner:
        arguments.append(given_by(request.get("by")))
    return arguments


def read_limit(command, request):
    """How many entries of the list are asked for; None means all of them."""
    if command.list_field is None or "first" not in request:
        return None
    return checked_amount(request["first"])


def shorten_list(command, result, limit):
    if limit is None:
        return result
    return {**result, command.list_field: result[command.list_field][:limit]}


def perform(bank, request):
    """Carries out a request, without noting it.

    Returns its command, the arguments of the action and the answer.
    """
    command = find_command(request["do"])
    arguments = read_arguments(command, request)
    limit = read_limit(command, request)
    result = command.action(bank, *arguments)
    return command, arguments, {"ok": True, **shorten_list(command, result, limit)}


def refusal_answer(refusal):
    reply = {"ok": False, "error": refusal.code}
    if refusal.at is not None:
        reply["at"] = refusal.at
    return reply


def answer(bank, request):
    try:
        command, arguments, reply = perform(bank, request)
    except Refused as refusal:
        return refusal_answer(refusal)
    if command.is_noted:
        bank.note_accepted(request["do"], command.action, arguments)
    return reply
