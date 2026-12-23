"""The commands, and the checks they share.

Errors are answered in this order: unknown_command, nothing_to_undo,
bad_command, bad_name, bad_amount, bad_day, unknown_account, unknown_hold,
unknown_payment, exists, reserved, same_account, closed, not_allowed, frozen,
not_empty, over_daily_limit, insufficient.
`nothing_to_undo` is raised by the journal for `undo`, which has no other checks.
`bad_command` is raised by `batch`, before it carries out any of its commands. For
the other commands `_carry_out` checks in this order (a `kind` that has no fee
counts as `unknown_command`), up to `not_allowed`; the later errors are raised by the
bank while the command acts.

A new command is a function plus one entry in COMMANDS that says which of its
fields name a kind of fee, give a name (which must be free), hold an amount or a number from 0
(which may be allowed to be null), a day still to come or one up to today, or look up an account,
a hold or a payment, or list the accounts that get money, each with a weight
(`weighted_receivers`). A command whose accounts must differ says so with
`distinct`. A command that names a closed account is refused unless it says
`allows_closed`, and one that `bank` is excluded from says `not_for_bank`.

An account with an owner can only be changed by the owner (`by`). This holds for
every account a command looks up and for the account of each hold and payment it
names, unless the command only reads. A field whose account merely gets money is
declared in `pays_into` and needs no permission. If it takes money out of an account, its answer includes `_left`
of that account (not so `next_day`). A command that changes a balance hands the
bank the `kind` of the entry, which is its own name (`request["do"]`). A command
that only reads and answers a list names that field in `listed`; `_carry_out`
then handles `first` for it. A command that only reads says so with `reads_only`;
every other accepted command that acts on the bank is noted for `audit` and
recorded in the journal, so that `undo` can take it back. A command must do the
same each time it is carried out on the same bank, because `undo` carries out the
earlier ones anew.
A command whose name begins with `set_` answers `before`, the value that was
valid until then.

`batch` carries out other commands (`of_commands`). Each command can be one of
them, unless it acts on the journal or is itself made of commands. A refused one
leaves the bank partly changed, so `_run` has the journal restore it.

`next_day` carries out each payment of the new day as a `transfer` command of its
own, but neither notes nor records it: it is part of the `next_day`. It needs no
permission of an owner.
"""

from typing import Callable, NamedTuple, Optional

from bank import BANK
from refusal import Refused
from summary import day_summary

MAX_NAME_LENGTH = 12
FEE_KINDS = ("withdraw", "transfer")


class Command(NamedTuple):
    act: Callable
    fee_kinds: tuple = ()
    new_names: tuple = ()
    free_names: tuple = ()  # new names that no account may have yet
    new_names_or_null: tuple = ()
    amounts: tuple = ()  # whole numbers of at least 1
    from_zero: tuple = ()  # whole numbers of at least 0
    from_zero_or_null: tuple = ()
    later_days: tuple = ()  # days after today
    days_so_far: tuple = ()  # days from 1 up to today
    accounts: tuple = ()
    pays_into: tuple = ()  # account fields that only get money
    # fields listing {"account", "weight"}: accounts that only get money
    weighted_receivers: tuple = ()
    not_for_bank: bool = False  # if so, `bank` is `reserved`
    hold_numbers: tuple = ()  # of holds that have not ended
    payment_numbers: tuple = ()  # of payments still to come
    distinct: bool = False  # the accounts must differ from each other
    allows_closed: bool = False  # if not, a closed account is refused
    listed: Optional[str] = None
    reads_only: bool = False  # if not, `audit` lists it and `undo` takes it back
    on_journal: bool = False  # acts on the journal; never listed or taken back
    of_commands: bool = False  # carries out other commands, all or none


def _undo(journal, request):
    journal.undo(redo=_perform)
    return {}


def _batch(bank, request):
    steps = request["commands"]
    if not all(_may_be_batched(step.get("do")) for step in steps):
        raise Refused("bad_command")
    return {"results": [_step(bank, at, step) for at, step in enumerate(steps)]}


def _step(bank, at, request):
    """The answer to the command at position `at` of a batch."""
    try:
        return _accepted(_carry_out(bank, request))
    except Refused as refusal:
        raise Refused(refusal.code, at=at) from refusal


def _open(bank, request):
    bank.open(request["account"])
    return {}


def _rename(bank, request):
    bank.rename(request["account"], request["name"])
    return {}


def _balance(bank, request):
    return {"balance": bank.balance(request["account"])}


def _freeze(bank, request):
    bank.freeze(request["account"])
    return {}


def _unfreeze(bank, request):
    bank.unfreeze(request["account"])
    return {}


def _close(bank, request):
    bank.close(request["account"])
    return {}


def _set_limit(bank, request):
    return {"before": bank.set_limit(request["account"], request["limit"])}


def _set_minimum(bank, request):
    return {"before": bank.set_minimum(request["account"], request["amount"])}


def _set_owner(bank, request):
    return {"before": bank.set_owner(request["account"], request["owner"])}


def _set_daily_limit(bank, request):
    return {"before": bank.set_daily_limit(request["account"], request["amount"])}


def _next_day(bank, request):
    day = bank.next_day()
    return {"day": day, "failed": _pay(bank, bank.take_due_payments())}


def _pay(bank, due):
    """Try each payment as a transfer and return those that were refused."""
    failed = []
    for number, payment in due:
        try:
            _carry_out(bank, _as_transfer(payment), needs_permission=False)
        except Refused as refusal:
            failed.append({"payment": number, "error": refusal.code})
    return failed


def _as_transfer(payment):
    return {"do": "transfer", **_payment_fields(payment)}


def _payment_fields(payment):
    """The fields a payment shares with the transfer it becomes."""
    return {"from": payment.source, "to": payment.target, "amount": payment.amount}


def _schedule(bank, request):
    number = bank.schedule(
        request["from"], request["to"], request["amount"], request["day"]
    )
    return {"payment": number}


def _cancel_payment(bank, request):
    bank.cancel_payment(request["payment"])
    return {}


def _payments(bank, request):
    return {
        "payments": [
            {"payment": number, **_payment_fields(payment), "day": payment.day}
            for number, payment in bank.payments()
        ]
    }


def _set_fee(bank, request):
    return {"before": bank.set_fee(request["kind"], request["rate"])}


def _hold(bank, request):
    return {"hold": bank.hold(request["account"], request["amount"])}


def _release(bank, request):
    bank.release(request["hold"])
    return {}


def _capture(bank, request):
    account = bank.capture(request["hold"], kind=request["do"])
    return _left(bank, account)


def _holds(bank, request):
    return {
        "holds": [
            {"hold": number, "amount": amount}
            for number, amount in bank.holds(request["account"])
        ]
    }


def _available(bank, request):
    return {"available": bank.left(request["account"])}


def _left(bank, account):
    return {"left": bank.left(account)}


def _history(bank, request):
    return {"entries": bank.history(request["account"])}


def _audit(bank, request):
    return {"commands": bank.audit()}


def _accounts(bank, request):
    return {
        "accounts": [
            {"account": name, "balance": balance} for name, balance in bank.accounts()
        ]
    }


def _summary(bank, request):
    return {
        "accounts": [
            {"account": name, **day_summary(bank.history(name), request["day"])}
            for name, _ in bank.accounts()
        ]
    }


def _total(bank, request):
    return {"total": bank.total()}


def _deposit(bank, request):
    bank.deposit(request["account"], request["amount"], kind=request["do"])
    return _balance(bank, request)


def _withdraw(bank, request):
    bank.withdraw(request["account"], request["amount"], kind=request["do"])
    return {**_balance(bank, request), **_left(bank, request["account"])}


def _interest(bank, request):
    paid = bank.pay_interest(request["rate"], kind=request["do"])
    return {"paid": paid, **_left(bank, BANK)}


def _transfer(bank, request):
    source, target = request["from"], request["to"]
    bank.transfer(source, target, request["amount"], kind=request["do"])
    return _left(bank, source)


def _split(bank, request):
    source = request["from"]
    receivers = [(to["account"], to["weight"]) for to in request["to"]]
    shares = bank.split(source, receivers, request["amount"], kind=request["do"])
    return {"shares": shares, **_left(bank, source)}


COMMANDS = {
    "open": Command(_open, new_names=("account",)),
    "rename": Command(
        _rename,
        new_names=("name",),
        free_names=("name",),
        accounts=("account",),
        not_for_bank=True,
    ),
    "set_owner": Command(
        _set_owner, new_names_or_null=("owner",), accounts=("account",)
    ),
    "deposit": Command(
        _deposit, amounts=("amount",), accounts=("account",), pays_into=("account",)
    ),
    "withdraw": Command(_withdraw, amounts=("amount",), accounts=("account",)),
    "balance": Command(
        _balance, accounts=("account",), allows_closed=True, reads_only=True
    ),
    "transfer": Command(
        _transfer,
        amounts=("amount",),
        accounts=("from", "to"),
        pays_into=("to",),
        distinct=True,
    ),
    "split": Command(
        _split,
        amounts=("amount",),
        accounts=("from",),
        weighted_receivers=("to",),
        distinct=True,
    ),
    "schedule": Command(
        _schedule,
        amounts=("amount",),
        later_days=("day",),
        accounts=("from", "to"),
        pays_into=("to",),
        distinct=True,
    ),
    "cancel_payment": Command(_cancel_payment, payment_numbers=("payment",)),
    "payments": Command(_payments, listed="payments", reads_only=True),
    "interest": Command(_interest, amounts=("rate",)),
    "history": Command(
        _history,
        accounts=("account",),
        allows_closed=True,
        listed="entries",
        reads_only=True,
    ),
    "close": Command(_close, accounts=("account",), not_for_bank=True),
    "freeze": Command(_freeze, accounts=("account",)),
    "unfreeze": Command(_unfreeze, accounts=("account",)),
    "set_limit": Command(_set_limit, from_zero=("limit",), accounts=("account",)),
    "set_minimum": Command(
        _set_minimum,
        from_zero=("amount",),
        accounts=("account",),
        not_for_bank=True,
    ),
    "set_daily_limit": Command(
        _set_daily_limit,
        from_zero_or_null=("amount",),
        accounts=("account",),
        not_for_bank=True,
    ),
    "next_day": Command(_next_day),
    "set_fee": Command(_set_fee, fee_kinds=("kind",), from_zero=("rate",)),
    "audit": Command(_audit, listed="commands", reads_only=True),
    "accounts": Command(_accounts, listed="accounts", reads_only=True),
    "total": Command(_total, reads_only=True),
    "summary": Command(
        _summary, days_so_far=("day",), listed="accounts", reads_only=True
    ),
    "hold": Command(_hold, amounts=("amount",), accounts=("account",)),
    "release": Command(_release, hold_numbers=("hold",)),
    "capture": Command(_capture, hold_numbers=("hold",)),
    "holds": Command(_holds, accounts=("account",), listed="holds", reads_only=True),
    "available": Command(_available, accounts=("account",), reads_only=True),
    "undo": Command(_undo, on_journal=True),
    "batch": Command(_batch, of_commands=True),
}


def _find_command(do):
    if not isinstance(do, str) or do not in COMMANDS:
        raise Refused("unknown_command")
    return COMMANDS[do]


def _may_be_batched(do):
    """An unknown command may: it is refused when its turn comes."""
    try:
        command = _find_command(do)
    except Refused:
        return True
    return not (command.on_journal or command.of_commands)


def _check_fee_kind(kind):
    if kind not in FEE_KINDS:
        raise Refused("unknown_command")


def _clean_name(name):
    name = name.strip()
    if not 1 <= len(name) <= MAX_NAME_LENGTH:
        raise Refused("bad_name")
    return name


def _clean_names(command, request):
    """The request with the names it gives trimmed and checked."""
    given = [f for f in command.new_names_or_null if request[f] is not None]
    cleaned = {f: _clean_name(request[f]) for f in (*command.new_names, *given)}
    return {**request, **cleaned}


def _check_amount(amount, minimum=1):
    # type() rather than isinstance(): true is an int to Python.
    if type(amount) is not int or amount < minimum:
        raise Refused("bad_amount")


def _check_weights(receivers):
    """There is someone to receive, and each weight is a whole number from 1."""
    if not receivers:
        raise Refused("bad_amount")
    for receiver in receivers:
        _check_amount(receiver["weight"])


def _check_day(day, first, last=None):
    """A whole number from `first`, and up to `last` if there is one."""
    # type() for the same reason as in `_check_amount`.
    if type(day) is not int or day < first or (last is not None and day > last):
        raise Refused("bad_day")


def _check_days(bank, command, request):
    for field in command.later_days:
        _check_day(request[field], first=bank.today() + 1)
    for field in command.days_so_far:
        _check_day(request[field], first=1, last=bank.today())


def _check_account(bank, account):
    if not bank.has(account):
        raise Refused("unknown_account")


def _check_hold(bank, number):
    if not bank.has_hold(number):
        raise Refused("unknown_hold")


def _check_payment(bank, number):
    if not bank.has_payment(number):
        raise Refused("unknown_payment")


def _check_numbered(bank, command, request):
    """The holds and payments the command names are there."""
    for field in command.hold_numbers:
        _check_hold(bank, request[field])
    for field in command.payment_numbers:
        _check_payment(bank, request[field])


def _check_choice(command, names):
    """The command may be used on these accounts."""
    if command.not_for_bank and BANK in names:
        raise Refused("reserved")
    if command.distinct and len(set(names)) < len(names):
        raise Refused("same_account")


def _named_accounts(command, request):
    """Every account the command looks up by name."""
    names = [request[field] for field in command.accounts]
    for field in command.weighted_receivers:
        names += [receiver["account"] for receiver in request[field]]
    return names


def _check_accounts(bank, command, request):
    """What it names is there or free, may be named, differs if it must, is open."""
    names = _named_accounts(command, request)
    for name in names:
        _check_account(bank, name)
    _check_numbered(bank, command, request)
    for field in command.free_names:
        bank.check_free(request[field])
    _check_choice(command, names)
    if not command.allows_closed and any(bank.is_closed(name) for name in names):
        raise Refused("closed")


def _changed_accounts(bank, command, request):
    """The accounts the command takes money from or changes in any other way."""
    for field in command.accounts:
        if field not in command.pays_into:
            yield request[field]
    for field in command.hold_numbers:
        yield bank.hold_account(request[field])
    for field in command.payment_numbers:
        yield bank.payment_source(request[field])


def _check_allowed(bank, command, request):
    """An account with an owner is changed only by the owner."""
    if command.reads_only:
        return
    for account in _changed_accounts(bank, command, request):
        owner = bank.owner(account)
        if owner is not None and request.get("by") != owner:
            raise Refused("not_allowed")


def _asks_for_first(command, request):
    return command.listed is not None and "first" in request


def _amount_fields(command, request):
    """The fields that must hold a whole number of at least 1."""
    if _asks_for_first(command, request):
        return (*command.amounts, "first")
    return command.amounts


def _check_numbers(command, request):
    for field in _amount_fields(command, request):
        _check_amount(request[field])
    for field in command.weighted_receivers:
        _check_weights(request[field])
    for field in command.from_zero:
        _check_amount(request[field], minimum=0)
    for field in command.from_zero_or_null:
        if request[field] is not None:
            _check_amount(request[field], minimum=0)


def _shorten(command, request, reply):
    """Cut the list in the reply to its first `first` entries, if asked to."""
    if not _asks_for_first(command, request):
        return reply
    return {**reply, command.listed: reply[command.listed][: request["first"]]}


def _carry_out(bank, request, needs_permission=True):
    """Check and carry out one command that acts on the bank, without noting it."""
    command = _find_command(request.get("do"))
    for field in command.fee_kinds:
        _check_fee_kind(request[field])
    request = _clean_names(command, request)
    _check_numbers(command, request)
    _check_days(bank, command, request)
    _check_accounts(bank, command, request)
    if needs_permission:
        _check_allowed(bank, command, request)
    reply = command.act(bank, request)  # raises if the command is refused
    return _shorten(command, request, reply)


def _perform(bank, request):
    """Carry out a command as given by itself, and note it for `audit`."""
    reply = _carry_out(bank, request)
    if not _find_command(request["do"]).reads_only:
        bank.note_command(request["do"])
    return reply


def _perform_or_restore(journal, command, request):
    try:
        return _perform(journal.bank, request)
    except Refused:
        if command.of_commands:
            journal.restore(redo=_perform)
        raise


def _run(journal, request):
    command = _find_command(request.get("do"))
    if command.on_journal:
        return command.act(journal, request)
    reply = _perform_or_restore(journal, command, request)
    if not command.reads_only:
        journal.record(request)
    return reply


def _accepted(reply):
    return {"ok": True, **reply}


def answer(journal, request):
    """Carry out one command and return the object that answers it."""
    try:
        return _accepted(_run(journal, request))
    except Refused as refusal:
        return {"ok": False, "error": refusal.code, **refusal.details}
