"""Turns one command object into its answer object.

Each handler checks in the order the errors take precedence:
unknown_command, nothing_to_undo, bad_command, bad_name, bad_amount, bad_day,
unknown_account, unknown_hold, unknown_payment, exists, reserved, same_account,
closed, not_allowed, frozen, not_empty, over_daily_limit, insufficient.

Any command can say in `by` who gives it; in a batch each command says so itself.

A command whose name begins with `set_` answers with `before`, the value that
was valid until then.

A command that takes money out of an account also answers with `left`.

A command that only reads is marked with `reading`, which keeps it out of the
audit list. If it answers with a list, it is wrapped in `listing` instead, which
marks it too and gives it `first`. A list of things that have a number begins with the highest
number; only the history is listed oldest first. A list of accounts is sorted by
name, in the order of `bank.name_order`.

Every accepted command that does not only read can be taken back by `undo`, which
is itself neither kept in the audit list nor taken back.

A `batch` is one such command, whatever the commands in it do. If one of them is
refused, so is the batch, and its answer says `at` which position that was.
"""

from errors import Refused
from fields import check_amount, clean_name
from shares import divide

NOT_IN_BATCH = ("batch", "undo")


def reading(handler):
    """Mark a command that only reads."""
    handler.only_reads = True
    return handler


def only_reads(handler):
    return getattr(handler, "only_reads", False)


def listing(handler):
    """Let a reading command carry `first` to shorten the list it answers with."""

    def handle(bank, command):
        # Checked before the handler runs: bad_amount precedes unknown_account.
        first = check_amount(command["first"]) if "first" in command else None
        fields = handler(bank, command)
        return {
            key: value[:first] if isinstance(value, list) else value
            for key, value in fields.items()
        }

    return reading(handle)


def open_account(bank, command):
    bank.open(clean_name(command["account"]))
    return {}


def rename_account(bank, command):
    bank.rename(command["account"], clean_name(command["name"]))
    return {}


def close_account(bank, command):
    bank.close(command["account"])
    return {}


def deposit(bank, command):
    amount = check_amount(command["amount"])
    return {"balance": bank.deposit(command["account"], amount)}


def withdraw(bank, command):
    amount = check_amount(command["amount"])
    name = command["account"]
    return {"balance": bank.withdraw(name, amount), "left": bank.left(name)}


def transfer(bank, command):
    amount = check_amount(command["amount"])
    source = command["from"]
    bank.transfer(source, command["to"], amount)
    return {"left": bank.left(source)}


def split(bank, command):
    parts = command["to"]
    if not parts:
        raise Refused("bad_command")
    amount = check_amount(command["amount"])
    weights = [check_amount(part["weight"]) for part in parts]
    shares = divide(amount, weights)
    source = command["from"]
    bank.split(source, [part["account"] for part in parts], shares)
    return {"shares": shares, "left": bank.left(source)}


def hold(bank, command):
    amount = check_amount(command["amount"])
    return {"hold": bank.hold(command["account"], amount)}


def release(bank, command):
    bank.release(command["hold"])
    return {}


def capture(bank, command):
    name = bank.capture(command["hold"])
    return {"left": bank.left(name)}


@listing
def holds(bank, command):
    return {"holds": bank.holds(command["account"])}


@reading
def available(bank, command):
    return {"available": bank.left(command["account"])}


@reading
def balance(bank, command):
    return {"balance": bank.balance(command["account"])}


def set_owner(bank, command):
    return {"before": bank.set_owner(command["account"], command["owner"])}


def freeze(bank, command):
    bank.freeze(command["account"])
    return {}


def unfreeze(bank, command):
    bank.unfreeze(command["account"])
    return {}


def set_limit(bank, command):
    limit = check_amount(command["limit"], least=0)
    return {"before": bank.set_limit(command["account"], limit)}


def set_minimum(bank, command):
    minimum = check_amount(command["amount"], least=0)
    return {"before": bank.set_minimum(command["account"], minimum)}


def set_daily_limit(bank, command):
    limit = command["amount"]
    if limit is not None:  # None stands for no limit
        check_amount(limit, least=0)
    return {"before": bank.set_daily_limit(command["account"], limit)}


def next_day(bank, command):
    day, failed = bank.next_day()
    return {"day": day, "failed": failed}


def schedule(bank, command):
    amount = check_amount(command["amount"])
    source, target = command["from"], command["to"]
    return {"payment": bank.schedule(source, target, amount, command["day"])}


def cancel_payment(bank, command):
    bank.cancel_payment(command["payment"])
    return {}


@listing
def payments(bank, command):
    return {"payments": bank.payments()}


def set_fee(bank, command):
    rate = check_amount(command["rate"], least=0)
    return {"before": bank.set_fee(command["kind"], rate)}


def interest(bank, command):
    rate = check_amount(command["rate"])
    return {"paid": bank.pay_interest(rate)}


@listing
def accounts(bank, command):
    entries = [
        {"account": name, "balance": bank.balance(name)} for name in bank.names()
    ]
    return {"accounts": entries}


@listing
def summary(bank, command):
    return {"accounts": bank.summary(command["day"])}


@reading
def total(bank, command):
    return {"total": bank.total()}


@listing
def history(bank, command):
    return {"entries": bank.history(command["account"])}


@listing
def audit(bank, command):
    return {"commands": bank.audit()}


def undo(bank, command):
    give_anew(bank, bank.take_back())
    return {}


def batch(bank, command):
    parts = command["commands"]
    # A tuple is searched by equality, so a `do` such as a list is fine.
    if any(part.get("do") in NOT_IN_BATCH for part in parts):
        raise Refused("bad_command")
    results = []
    for at, part in enumerate(parts):
        try:
            results.append(accepted(carry_out(bank, part)))
        except Refused as refusal:
            give_anew(bank, bank.start_over())  # drops what the batch has done
            raise Refused(refusal.code, at=at) from refusal
    return {"results": results}


HANDLERS = {
    "open": open_account,
    "close": close_account,
    "rename": rename_account,
    "deposit": deposit,
    "withdraw": withdraw,
    "balance": balance,
    "transfer": transfer,
    "split": split,
    "history": history,
    "set_owner": set_owner,
    "freeze": freeze,
    "unfreeze": unfreeze,
    "set_limit": set_limit,
    "set_daily_limit": set_daily_limit,
    "set_minimum": set_minimum,
    "next_day": next_day,
    "schedule": schedule,
    "cancel_payment": cancel_payment,
    "payments": payments,
    "set_fee": set_fee,
    "interest": interest,
    "audit": audit,
    "accounts": accounts,
    "total": total,
    "summary": summary,
    "hold": hold,
    "release": release,
    "capture": capture,
    "holds": holds,
    "available": available,
    "undo": undo,
    "batch": batch,
}


def find_handler(do):
    # A `do` that is not text (a list, say) cannot be looked up in the table.
    if not isinstance(do, str) or do not in HANDLERS:
        raise Refused("unknown_command")
    return HANDLERS[do]


def carry_out(bank, command):
    """Do what the command says, without noting it; return its answer's fields."""
    do = command.get("do")
    handler = find_handler(do)
    bank.start_command(do, command.get("by"))
    return handler(bank, command)


def perform(bank, command):
    """Carry out the command and note it; return its fields or raise `Refused`."""
    fields = carry_out(bank, command)
    handler = find_handler(command["do"])
    if not only_reads(handler) and handler is not undo:
        bank.note_accepted(command)
    return fields


def give_anew(bank, commands):
    for command in commands:
        perform(bank, command)  # was accepted before, so it is accepted again


def accepted(fields):
    return {"ok": True, **fields}


def answer(bank, command):
    try:
        fields = perform(bank, command)
    except Refused as refusal:
        return {"ok": False, "error": refusal.code, **refusal.details}
    return accepted(fields)
