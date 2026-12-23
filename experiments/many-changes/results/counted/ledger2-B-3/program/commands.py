"""The commands: what each one takes, does and answers.

Errors come out in the required order because `execute` checks in this order:
the command and its fixed words, then its weighted accounts (bad_command for
their form, bad_amount for a weight), then the names it gives, then its amounts,
other numbers and `first`; only then does the command run, and it must check
nothing_to_undo, bad_command, bad_day, unknown_account, unknown_hold,
unknown_payment, exists, reserved, same_account, closed, not_allowed, frozen,
not_empty, over_daily_limit, insufficient in turn.

Any request may carry `by`, the person giving it (see `Bank._check_allowed`).
"""

from dataclasses import dataclass
from typing import Callable, Optional

import fields
from bank import FEE_KINDS, HOUSE
from errors import Refused
from shares import divide


@dataclass(frozen=True)
class Command:
    run: Callable  # (bank, request) -> the fields to answer besides "ok"
    gives_names: tuple = ()  # request fields that name something new
    amounts: tuple = ()  # request fields that must be at least 1
    from_zero: tuple = ()  # request fields that hold a number of at least 0
    from_zero_or_null: tuple = ()  # the same, but null is allowed too
    gives_names_or_null: tuple = ()  # the same, but null is allowed too
    # request fields that list accounts with their weights
    weighted: tuple = ()
    # (request field, allowed words) for fields that take one of a few words
    choices: tuple = ()
    reads_only: bool = False  # such a command is left out of the audit
    # A command that changes things but is itself neither audited nor undoable.
    unlogged: bool = False
    batchable: bool = True  # whether a batch may contain it
    # The answer field holding a list, for commands that only read. Such a
    # command takes `first`.
    lists: Optional[str] = None


def _undo(bank, request):
    bank.undo()
    return {}


def _batch(bank, request):
    """Run all the commands of a batch, or none of them."""
    commands = request["commands"]
    _check_batch(commands)
    results = []
    for position, inner in enumerate(commands):
        try:
            _, _, answer = _carry_out(bank, inner)
        except Refused as refusal:
            bank.replay()  # the batch is not logged, so this takes it back
            raise Refused(refusal.code, at=position) from refusal
        results.append(answer)
    return {"results": results}


def _check_batch(commands):
    """Refuse, before any of it runs, what cannot be run as a batch."""
    if not isinstance(commands, list) or any(map(_barred, commands)):
        raise Refused("bad_command")


def _barred(request):
    """Whether this is a known command that no batch may contain."""
    try:
        return not _find(request).batchable
    except Refused:
        return False  # unknown: refused in its turn, with its position


def _open(bank, request):
    bank.open(request["account"])
    return {}


def _rename(bank, request):
    bank.rename(request["account"], request["name"], by=request["by"])
    return {}


def _deposit(bank, request):
    name, amount = request["account"], request["amount"]
    return {"balance": bank.deposit(name, amount, kind=request["do"])}


def _left(bank, name):
    """What every command that takes money out of an account also answers."""
    return {"left": bank.available(name)}


def _withdraw(bank, request):
    name, amount = request["account"], request["amount"]
    balance = bank.withdraw(name, amount, kind=request["do"],
                            by=request["by"])
    return {"balance": balance, **_left(bank, name)}


def _transfer(bank, request):
    source, target = request["from"], request["to"]
    bank.transfer(source, target, request["amount"], kind=request["do"],
                  by=request["by"])
    return _left(bank, source)


def _split(bank, request):
    source = request["from"]
    targets, weights = zip(*request["to"])
    shares = divide(request["amount"], weights)
    bank.split(source, list(zip(targets, shares)), kind=request["do"],
               by=request["by"])
    return {"shares": shares, **_left(bank, source)}


def _interest(bank, request):
    paid = bank.pay_interest(request["rate"], kind=request["do"])
    return {"paid": paid, **_left(bank, HOUSE)}


def _balance(bank, request):
    return {"balance": bank.balance(request["account"])}


def _freeze(bank, request):
    bank.freeze(request["account"], by=request["by"])
    return {}


def _unfreeze(bank, request):
    bank.unfreeze(request["account"], by=request["by"])
    return {}


def _hold(bank, request):
    name, amount = request["account"], request["amount"]
    return {"hold": bank.hold(name, amount, by=request["by"])}


def _release(bank, request):
    bank.release(request["hold"], by=request["by"])
    return {}


def _capture(bank, request):
    name = bank.capture(request["hold"], kind=request["do"],
                        by=request["by"])
    return _left(bank, name)


def _holds(bank, request):
    return {"holds": bank.holds(request["account"])}


def _available(bank, request):
    return {"available": bank.free_amount(request["account"])}


def _close(bank, request):
    bank.close(request["account"], by=request["by"])
    return {}


def _set_limit(bank, request):
    name, limit = request["account"], request["limit"]
    return {"before": bank.set_limit(name, limit, by=request["by"])}


def _set_minimum(bank, request):
    name, minimum = request["account"], request["amount"]
    return {"before": bank.set_minimum(name, minimum, by=request["by"])}


def _set_owner(bank, request):
    name, owner = request["account"], request["owner"]
    return {"before": bank.set_owner(name, owner, by=request["by"])}


def _set_fee(bank, request):
    return {"before": bank.set_fee(request["kind"], request["rate"])}


def _next_day(bank, request):
    day = bank.next_day()
    return {"day": day, "failed": _run_due_payments(bank)}


def _run_due_payments(bank):
    """Give a transfer for each payment of today; list those refused."""
    failed = []
    for number, payment in bank.take_due_payments():
        try:
            # Not logged: replaying `next_day` runs the payments again.
            # Needs no permission, so it goes in the name of the owner.
            owner = bank.owner(payment["from"])
            _carry_out(bank, {"do": "transfer", **payment, "by": owner})
        except Refused as refusal:
            failed.append({"payment": number, "error": refusal.code})
    return failed


def _schedule(bank, request):
    number = bank.schedule(request["from"], request["to"],
                           request["amount"], request["day"],
                           by=request["by"])
    return {"payment": number}


def _cancel_payment(bank, request):
    bank.cancel_payment(request["payment"], by=request["by"])
    return {}


def _payments(bank, request):
    return {"payments": bank.payments()}


def _set_daily_limit(bank, request):
    name, limit = request["account"], request["amount"]
    return {"before": bank.set_daily_limit(name, limit,
                                           by=request["by"])}


def _history(bank, request):
    return {"entries": bank.history(request["account"])}


def _accounts(bank, request):
    return {"accounts": bank.accounts()}


def _summary(bank, request):
    return {"accounts": bank.summary(request["day"])}


def _total(bank, request):
    return {"total": bank.total()}


def _audit(bank, request):
    return {"commands": bank.logged_commands()}


COMMANDS = {
    "open": Command(_open, gives_names=("account",)),
    "rename": Command(_rename, gives_names=("name",)),
    "deposit": Command(_deposit, amounts=("amount",)),
    "withdraw": Command(_withdraw, amounts=("amount",)),
    "interest": Command(_interest, amounts=("rate",)),
    "balance": Command(_balance, reads_only=True),
    "transfer": Command(_transfer, amounts=("amount",)),
    "split": Command(_split, amounts=("amount",), weighted=("to",)),
    "history": Command(_history, reads_only=True, lists="entries"),
    "freeze": Command(_freeze),
    "unfreeze": Command(_unfreeze),
    "close": Command(_close),
    "set_limit": Command(_set_limit, from_zero=("limit",)),
    "set_minimum": Command(_set_minimum, from_zero=("amount",)),
    "set_owner": Command(_set_owner, gives_names_or_null=("owner",)),
    "next_day": Command(_next_day),
    "schedule": Command(_schedule, amounts=("amount",)),
    "cancel_payment": Command(_cancel_payment),
    "payments": Command(_payments, reads_only=True, lists="payments"),
    "set_daily_limit": Command(
        _set_daily_limit, from_zero_or_null=("amount",)
    ),
    "set_fee": Command(
        _set_fee, from_zero=("rate",), choices=(("kind", FEE_KINDS),)
    ),
    "audit": Command(_audit, reads_only=True, lists="commands"),
    "accounts": Command(_accounts, reads_only=True, lists="accounts"),
    "total": Command(_total, reads_only=True),
    "summary": Command(_summary, reads_only=True, lists="accounts"),
    "hold": Command(_hold, amounts=("amount",)),
    "release": Command(_release),
    "capture": Command(_capture),
    "holds": Command(_holds, reads_only=True, lists="holds"),
    "available": Command(_available, reads_only=True),
    "undo": Command(_undo, unlogged=True, batchable=False),
    "batch": Command(_batch, batchable=False),
}


def _find(request):
    do = request.get("do") if isinstance(request, dict) else None
    if not isinstance(do, str) or do not in COMMANDS:
        raise Refused("unknown_command")
    return COMMANDS[do]


def _checked(command, request):
    """The request with its names trimmed and all its values verified."""
    for key, allowed in command.choices:
        fields.choice(request[key], allowed)  # unknown_command comes first
    weighted = {key: fields.weighted_accounts(request[key])
                for key in command.weighted}  # its bad_command comes early
    names = {key: fields.new_name(request[key]) for key in command.gives_names}
    names.update({key: fields.new_name_or_null(request[key])
                  for key in command.gives_names_or_null})
    amounts = {key: fields.amount(request[key]) for key in command.amounts}
    numbers = {key: fields.from_zero(request[key]) for key in command.from_zero}
    optional = {key: fields.from_zero_or_null(request[key])
                for key in command.from_zero_or_null}
    first = _checked_first(command, request)
    return {"by": None, **request, **weighted, **names, **amounts, **numbers,
            **optional, **first}


def _checked_first(command, request):
    """`first`, verified, if this command takes it and the request has it."""
    if command.lists is None or "first" not in request:
        return {}
    # A count rather than money, but held to the same rule and error.
    return {"first": fields.amount(request["first"])}


def _shortened(command, request, result):
    """The answer with its list cut down to the `first` entries asked for."""
    if command.lists is None or "first" not in request:
        return result
    return {**result, command.lists: result[command.lists][:request["first"]]}


def _carry_out(bank, request):
    """Check and run a command, without logging it.

    Returns the command, the checked request and the answer of acceptance.
    """
    command = _find(request)
    checked = _checked(command, request)
    result = _shortened(command, checked, command.run(bank, checked))
    return command, checked, {"ok": True, **result}


def _refusal_answer(refusal):
    position = {} if refusal.at is None else {"at": refusal.at}
    return {"ok": False, "error": refusal.code, **position}


def execute(bank, request):
    """Carry out one decoded request and return the answer to it."""
    try:
        command, checked, answer = _carry_out(bank, request)
    except Refused as refusal:
        return _refusal_answer(refusal)
    if not (command.reads_only or command.unlogged):
        bank.log_command(command.run, checked)
    return answer
