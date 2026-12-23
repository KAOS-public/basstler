"""Turns one command object into its answer object.

Each handler returns the fields an accepted command answers with besides `ok`.
Handlers check their numbers before they touch any account, which keeps the
required order of errors.

The field `by` names who gives a command. Handlers that change an account or
what is its pass `giver(command)` on, so that its owner can be asked for.
"""

from errors import Refused
from owners import PROGRAM
from payments import Payment
from shares import divide


def read_whole_number(command, field, minimum):
    number = command[field]
    # type() rather than isinstance(): JSON true must not pass as 1.
    if type(number) is not int or number < minimum:
        raise Refused("bad_amount")
    return number


def read_amount(command):
    return read_whole_number(command, "amount", minimum=1)


def read_amount_or_zero(command):
    return read_whole_number(command, "amount", minimum=0)


def read_future_day(command, today):
    day = command["day"]
    # type() as for whole numbers: JSON true and 3.0 are no days.
    if type(day) is not int or day <= today:
        raise Refused("bad_day")
    return day


def read_day_so_far(command, today):
    """A day from the first one up to today."""
    day = command["day"]
    if type(day) is not int or not 1 <= day <= today:
        raise Refused("bad_day")
    return day


def giver(command):
    """Who gives the command, None if it does not say."""
    return command.get("by")


def open_account(bank, command):
    bank.accounts.open(command["account"])
    return {}


def rename(bank, command):
    name, new_name = command["account"], command["name"]
    # The accounts come first: they refuse what cannot be renamed.
    bank.accounts.rename(name, new_name, giver(command))
    bank.payments.rename_account(name, new_name)
    return {}


def deposit(bank, command):
    amount = read_amount(command)
    return {"balance": bank.accounts.deposit(command["account"], amount, command["do"])}


def withdraw(bank, command):
    amount = read_amount(command)
    kind = command["do"]
    fee = bank.fees[kind]
    name = command["account"]
    balance = bank.accounts.withdraw(name, amount, kind, giver(command), fee)
    return {"balance": balance}


def transfer(bank, command):
    amount = read_amount(command)
    kind = command["do"]
    fee = bank.fees[kind]
    sender, receiver = command["from"], command["to"]
    bank.accounts.transfer(sender, receiver, amount, kind, giver(command), fee)
    return {}


def split(bank, command):
    amount = read_amount(command)
    parts = command["to"]
    weights = [read_whole_number(part, "weight", minimum=1) for part in parts]
    # Without any receiver there is nothing to divide the amount over.
    if not parts:
        raise Refused("bad_command")
    shares = divide(amount, weights)
    receivers = [part["account"] for part in parts]
    bank.accounts.send(
        command["from"],
        list(zip(receivers, shares)),
        command["do"],
        giver(command),
        bank.fees["transfer"],
    )
    return {"shares": shares}


def balance(bank, command):
    return {"balance": bank.accounts.balance(command["account"])}


def list_accounts(bank, command):
    return {"accounts": bank.accounts.listing()}


def total(bank, command):
    return {"total": bank.accounts.total()}


def history(bank, command):
    return {"entries": bank.accounts.history(command["account"])}


def summary(bank, command):
    day = read_day_so_far(command, bank.accounts.today)
    return {"accounts": bank.accounts.summary(day)}


def freeze(bank, command):
    bank.accounts.freeze(command["account"], giver(command))
    return {}


def unfreeze(bank, command):
    bank.accounts.unfreeze(command["account"], giver(command))
    return {}


def set_owner(bank, command):
    bank.accounts.set_owner(command["account"], command["owner"], giver(command))
    return {}


def set_limit(bank, command):
    limit = read_whole_number(command, "limit", minimum=0)
    bank.accounts.set_limit(command["account"], limit, giver(command))
    return {}


def set_minimum(bank, command):
    minimum = read_amount_or_zero(command)
    bank.accounts.set_minimum(command["account"], minimum, giver(command))
    return {}


def next_day(bank, command):
    day = bank.accounts.next_day()
    return {"day": day, "failed": make_due_payments(bank, day)}


def make_due_payments(bank, day):
    """Makes the payments of the day and returns those that were refused."""
    failed = []
    for number, payment in bank.payments.take_due(day):
        try:
            # Not run(): a payment is part of `next_day`, not a kept command.
            fields = payment.transfer_fields()
            perform(bank, {"do": "transfer", "by": PROGRAM, **fields})
        except Refused as refusal:
            failed.append({"payment": number, "error": refusal.code})
    return failed


def schedule(bank, command):
    amount = read_amount(command)
    day = read_future_day(command, bank.accounts.today)
    sender, receiver = command["from"], command["to"]
    bank.accounts.check_parties(sender, [receiver], giver(command))
    return {"payment": bank.payments.add(Payment(sender, receiver, amount, day))}


def cancel_payment(bank, command):
    number = command["payment"]
    sender = bank.payments.find(number).sender
    bank.accounts.refuse_stranger(giver(command), sender)
    bank.payments.cancel(number)
    return {}


def list_payments(bank, command):
    return {"payments": bank.payments.listing()}


def set_daily_limit(bank, command):
    # null stands for no limit; anything else has to be a number.
    limit = command["amount"]
    if limit is not None:
        limit = read_amount_or_zero(command)
    bank.accounts.set_daily_limit(command["account"], limit, giver(command))
    return {}


def close(bank, command):
    bank.accounts.close(command["account"], giver(command))
    return {}


def hold(bank, command):
    amount = read_amount(command)
    return {"hold": bank.accounts.hold(command["account"], amount, giver(command))}


def release(bank, command):
    bank.accounts.release(command["hold"], giver(command))
    return {}


def capture(bank, command):
    bank.accounts.capture(command["hold"], command["do"], giver(command))
    return {}


def available(bank, command):
    return {"available": bank.accounts.available(command["account"])}


def set_fee(bank, command):
    amount = read_amount_or_zero(command)
    kind = command["kind"]
    # A list, not the table itself: a `kind` that is a list cannot be looked up.
    if kind not in list(bank.fees):
        raise Refused("unknown_command")
    bank.fees[kind] = amount
    return {}


def interest(bank, command):
    rate = read_whole_number(command, "rate", minimum=1)
    return {"paid": bank.accounts.pay_interest(rate, command["do"])}


def audit(bank, command):
    return {"commands": [accepted["do"] for accepted in bank.accepted]}


def undo(bank, command):
    """Takes back the last accepted command by running all earlier ones again."""
    if not bank.accepted:
        raise Refused("nothing_to_undo")
    replay(bank, bank.accepted[:-1])
    return {}


def batch(bank, command):
    """Carries out all of the commands or, if one is refused, none of them."""
    commands = command["commands"]
    # Checked before any command runs: it refuses the batch as a whole.
    if any(inner["do"] in NOT_IN_A_BATCH for inner in commands):
        raise Refused("bad_command")
    results = []
    for position, inner in enumerate(commands):
        try:
            results.append(accepted_answer(perform(bank, inner)))
        except Refused as refusal:
            # The batch is not kept yet, so this drops what it has done so far.
            replay(bank, bank.accepted)
            raise Refused(refusal.code, at=position)
    return {"results": results}


HANDLERS = {
    "open": open_account,
    "rename": rename,
    "deposit": deposit,
    "withdraw": withdraw,
    "balance": balance,
    "transfer": transfer,
    "split": split,
    "history": history,
    "freeze": freeze,
    "unfreeze": unfreeze,
    "set_limit": set_limit,
    "set_minimum": set_minimum,
    "set_owner": set_owner,
    "set_fee": set_fee,
    "close": close,
    "audit": audit,
    "accounts": list_accounts,
    "total": total,
    "summary": summary,
    "hold": hold,
    "release": release,
    "capture": capture,
    "interest": interest,
    "available": available,
    "undo": undo,
    "batch": batch,
    "next_day": next_day,
    "set_daily_limit": set_daily_limit,
    "schedule": schedule,
    "cancel_payment": cancel_payment,
    "payments": list_payments,
}

# The commands that only read.
READ_ONLY = {
    "balance", "history", "audit", "accounts", "total", "available", "payments",
    "summary",
}

# The commands that are not kept, so neither audited nor undone.
NOT_KEPT = READ_ONLY | {"undo"}

# A tuple, not a set: a `do` that is a list cannot be looked up in a set.
NOT_IN_A_BATCH = ("batch", "undo")


def find_handler(name):
    # A `do` that is not text (a list, say) cannot be looked up in the table.
    if not isinstance(name, str) or name not in HANDLERS:
        raise Refused("unknown_command")
    return HANDLERS[name]


def perform(bank, command):
    """Carries out one command without keeping it and returns its fields."""
    return find_handler(command["do"])(bank, command)


def run(bank, command):
    """Carries out one command, keeps it if it counts and returns its fields."""
    fields = perform(bank, command)
    if command["do"] not in NOT_KEPT:
        bank.accepted.append(command)
    return fields


def replay(bank, commands):
    """Starts over and runs the commands, which were all accepted before."""
    bank.start_over()
    for command in commands:
        run(bank, command)


def accepted_answer(fields):
    return {"ok": True, **fields}


def answer(bank, command):
    try:
        fields = run(bank, command)
    except Refused as refusal:
        return {"ok": False, "error": refusal.code, **refusal.details}
    return accepted_answer(fields)
