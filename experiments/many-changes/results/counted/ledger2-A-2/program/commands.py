"""Turns a command into its answer.

Each handler returns the fields of an accepted answer. It checks names before
amounts, and both before touching the accounts, so that the first error in the
required order is the one reported.

A handler that only reads and answers with a list is wrapped in _listing. A
list of numbered things begins with the highest number; only the history is
oldest first. The audit, a list of names without numbers, is oldest first too,
and so is "failed" of "next_day", which tells the order of the attempts.
Every list of accounts has the bank first and the others in name order, an order
it gets from Accounts.names.

A command that only reads belongs in READERS, any other in CHANGERS. Only the
accepted commands of CHANGERS are put on the audit list, and only those can be
undone. "undo" is in neither group, because it takes a command off that list.
"batch" is in CHANGERS, so an accepted batch is listed and undone as one
command, whatever it carries. The commands in it are not listed by themselves.

A handler of a command named "set_..." returns only the value that was valid
until then, and is wrapped in _setting.
"""

import checks
from shares import divide

NOT_IN_A_BATCH = ("batch", "undo")


def _open(accounts, command):
    accounts.open(checks.new_name(command["account"]))
    return {}


def _rename(accounts, command):
    new = checks.new_name(command["name"])
    accounts.rename(command["account"], new)
    return {}


def _close(accounts, command):
    accounts.close(command["account"])
    return {}


def _deposit(accounts, command):
    cents = checks.amount(command["amount"])
    balance = accounts.deposit(command["account"], cents, command["do"])
    return {"balance": balance}


def _taken_from(accounts, name, **fields):
    """Complete the answer of a command that took money out of an account."""
    return {**fields, "left": accounts.available(name)}


def _withdraw(accounts, command):
    cents = checks.amount(command["amount"])
    name = command["account"]
    balance = accounts.withdraw(name, cents, command["do"])
    return _taken_from(accounts, name, balance=balance)


def _transfer(accounts, command):
    cents = checks.amount(command["amount"])
    source = command["from"]
    accounts.transfer(source, command["to"], cents, command["do"])
    return _taken_from(accounts, source)


def _split(accounts, command):
    cents = checks.amount(command["amount"])
    receivers = checks.receivers(command["to"])
    weights = [checks.weight(receiver["weight"]) for receiver in receivers]
    shares = divide(cents, weights)
    targets = [receiver["account"] for receiver in receivers]
    portions = list(zip(targets, shares))
    accounts.split(command["from"], portions, command["do"])
    return {"shares": shares}


def _schedule(accounts, command):
    cents = checks.amount(command["amount"])
    number = accounts.schedule(command["from"], command["to"], cents, command["day"])
    return {"payment": number}


def _cancel_payment(accounts, command):
    accounts.cancel_payment(command["payment"])
    return {}


def _payments(accounts, command):
    listed = [
        {
            "payment": number,
            "from": payment.source,
            "to": payment.target,
            "amount": payment.amount,
            "day": payment.day,
        }
        for number, payment in accounts.payments()
    ]
    return {"payments": listed}


def _hold(accounts, command):
    cents = checks.amount(command["amount"])
    return {"hold": accounts.hold(command["account"], cents)}


def _release(accounts, command):
    accounts.release(command["hold"])
    return {}


def _capture(accounts, command):
    accounts.capture(command["hold"], command["do"])
    return {}


def _holds(accounts, command):
    listed = [
        {"hold": number, "amount": cents}
        for number, cents in accounts.holds(command["account"])
    ]
    return {"holds": listed}


def _available(accounts, command):
    return {"available": accounts.available(command["account"])}


def _balance(accounts, command):
    return {"balance": accounts.balance(command["account"])}


def _accounts(accounts, command):
    listed = [
        {"account": name, "balance": accounts.balance(name)}
        for name in accounts.names()
    ]
    return {"accounts": listed}


def _summary(accounts, command):
    listed = [
        {"account": name, **figures}
        for name, figures in accounts.summary(command["day"])
    ]
    return {"accounts": listed}


def _total(accounts, command):
    return {"total": accounts.total()}


def _freeze(accounts, command):
    accounts.freeze(command["account"])
    return {}


def _unfreeze(accounts, command):
    accounts.unfreeze(command["account"])
    return {}


def _setting(change):
    """Answer a "set_..." command with the value it replaced."""

    def handle(accounts, command):
        return {"before": change(accounts, command)}

    return handle


def _set_limit(accounts, command):
    limit = checks.limit(command["limit"])
    return accounts.set_limit(command["account"], limit)


def _set_minimum(accounts, command):
    cents = checks.minimum(command["amount"])
    return accounts.set_minimum(command["account"], cents)


def _set_daily_limit(accounts, command):
    cents = checks.daily_limit(command["amount"])
    return accounts.set_daily_limit(command["account"], cents)


def _set_owner(accounts, command):
    owner = checks.owner(command["owner"])
    return accounts.set_owner(command["account"], owner)


def _next_day(accounts, command):
    day, failed = accounts.next_day()
    listed = [{"payment": number, "error": code} for number, code in failed]
    return {"day": day, "failed": listed}


def _set_fee(accounts, command):
    kind = checks.fee_kind(command["kind"])
    return accounts.set_fee(kind, checks.rate(command["rate"]))


def _interest(accounts, command):
    rate = checks.interest_rate(command["rate"])
    return {"paid": accounts.pay_interest(rate, command["do"])}


def _listing(read):
    """Let a reading command carry "first", which shortens the answered list."""

    def handle(accounts, command):
        # None, for a command without "first", keeps the whole list.
        count = checks.amount(command["first"]) if "first" in command else None
        fields = read(accounts, command)
        return {
            key: value[:count] if isinstance(value, list) else value
            for key, value in fields.items()
        }

    return handle


def _history(accounts, command):
    return {"entries": accounts.history(command["account"])}


def _audit(accounts, command):
    return {"commands": accounts.audit()}


def _replay(accounts, commands):
    # Carrying out earlier commands again restores everything, including the
    # numbers given out next, for every command without code of its own.
    for earlier in commands:
        answer(accounts, earlier)


def _undo(accounts, command):
    _replay(accounts, accounts.rewind())
    return {}


def _batch(accounts, command):
    commands = command["commands"]
    # Judged before any of them runs. A tuple, because "do" may be unhashable.
    if any(inner.get("do") in NOT_IN_A_BATCH for inner in commands):
        raise checks.Refused("bad_command")
    results = []
    for position, inner in enumerate(commands):
        result = _carry_out(accounts, inner)
        if not result["ok"]:
            # The batch is not on the audit list yet, so this takes it back.
            _replay(accounts, accounts.restart())
            raise checks.Refused(result["error"], at=position)
        results.append(result)
    return {"results": results}


CHANGERS = {
    "open": _open,
    "rename": _rename,
    "close": _close,
    "deposit": _deposit,
    "withdraw": _withdraw,
    "transfer": _transfer,
    "split": _split,
    "freeze": _freeze,
    "unfreeze": _unfreeze,
    "set_limit": _setting(_set_limit),
    "set_fee": _setting(_set_fee),
    "set_minimum": _setting(_set_minimum),
    "set_daily_limit": _setting(_set_daily_limit),
    "set_owner": _setting(_set_owner),
    "next_day": _next_day,
    "hold": _hold,
    "release": _release,
    "capture": _capture,
    "interest": _interest,
    "batch": _batch,
    "schedule": _schedule,
    "cancel_payment": _cancel_payment,
}

READERS = {
    "balance": _balance,
    "history": _listing(_history),
    "audit": _listing(_audit),
    "accounts": _listing(_accounts),
    "total": _total,
    "summary": _listing(_summary),
    "holds": _listing(_holds),
    "available": _available,
    "payments": _listing(_payments),
}

HANDLERS = {**CHANGERS, **READERS, "undo": _undo}


def _handler(do):
    # A "do" that is not text may be unhashable, so test that first.
    if not isinstance(do, str) or do not in HANDLERS:
        raise checks.Refused("unknown_command")
    return HANDLERS[do]


def _carry_out(accounts, command):
    """Answer a command without putting it on the audit list."""
    # Every command says for itself who gives it, also each one in a batch.
    accounts.given_by(command.get("by"))
    try:
        fields = _handler(command.get("do"))(accounts, command)
    except checks.Refused as refusal:
        return {"ok": False, "error": refusal.code, **refusal.details}
    return {"ok": True, **fields}


def answer(accounts, command):
    reply = _carry_out(accounts, command)
    # Only an accepted "do" is sure to be hashable.
    if reply["ok"] and command["do"] in CHANGERS:
        accounts.note_command(command)
    return reply
