"""The commands: which fields each one takes and what it answers.

Every request may say in `by` who gives it. The bank refuses what only the
owner of an account may do, as only it knows where in the order that belongs.

Errors come out in the required order because `answer` checks in this order:
the command itself (including a command named in `kind`), then an empty list of
recipients, then new names, then amounts (including all weights, all limits, all rates and `first`),
and only then the bank is asked, which checks a day and then the accounts.

A command that takes money out of an account names the field holding that
account in `takes_from`; `answer` then adds `left` to what it answers. A
command whose request does not name that account, like `capture` or `interest`,
adds `left` itself.

A command that only reads is marked `reads_only`; every other command, once
accepted, is recorded for `audit` and `undo`. The exception is `undo` itself,
marked `takes_back`: it resets the bank and gives it all recorded requests but
the last one again.

A command that only reads and answers with a list names that answer field in
`lists`; `answer` then cuts the list to the request's `first`, if it has one.

A command whose name begins with `set_` answers with `before`, the value that
was valid until then.

`batch` carries out other commands, which are not recorded themselves; only the
batch is. When one of them is refused, the bank goes back to how it was before.

The bank records every balance change under the name of the command running,
for a batch under the names of the commands in it.
"""

from typing import Callable, NamedTuple

import fields
from bank import BANK_ACCOUNT
from errors import Refused

NOT_IN_BATCH = ("batch", "undo")


class Command(NamedTuple):
    run: Callable  # run(bank, **values) returns the answer's fields besides "ok"
    new_names: tuple = ()  # fields that give a name
    owners: tuple = ()  # fields that give the name of an owner, which may be null
    recipients: tuple = ()  # fields that list accounts with their weights
    amounts: tuple = ()  # fields that hold money
    limits: tuple = ()  # fields that hold a bound in money, which may be 0
    lookups: tuple = ()  # fields that only refer to something, taken as they are
    takes_from: str = ""  # the lookup naming the account that money leaves
    reads_only: bool = False  # changes nothing, so `audit` leaves it out
    lists: str = ""  # the answer field holding a list; only for read-only commands
    fee_kinds: tuple = ()  # fields that name a command with a fee
    rates: tuple = ()  # fields that hold a fee rate, which may be 0
    takes_back: bool = False  # takes back a recorded command, so is not recorded
    interest_rates: tuple = ()  # fields that hold an interest rate, at least 1
    daily_limits: tuple = ()  # fields that hold a daily limit, which may be null


def open_account(bank, account):
    bank.open(account)
    return {}


def rename(bank, account, name):
    bank.rename(account, name)
    return {}


def deposit(bank, account, amount):
    return {"balance": bank.deposit(account, amount)}


def withdraw(bank, account, amount):
    return {"balance": bank.withdraw(account, amount)}


def transfer(bank, amount, **accounts):
    # "from" is a Python keyword, so the two accounts cannot be named parameters.
    bank.transfer(accounts["from"], accounts["to"], amount)
    return {}


def split(bank, amount, to, **accounts):
    return {"shares": bank.split(accounts["from"], to, amount)}


def close(bank, account):
    bank.close(account)
    return {}


def freeze(bank, account):
    bank.freeze(account)
    return {}


def unfreeze(bank, account):
    bank.unfreeze(account)
    return {}


def set_owner(bank, account, owner):
    return {"before": bank.set_owner(account, owner)}


def set_limit(bank, account, limit):
    return {"before": bank.set_limit(account, limit)}


def set_minimum(bank, account, amount):
    return {"before": bank.set_minimum(account, amount)}


def next_day(bank):
    day, failed = bank.next_day()
    return {"day": day, "failed": failed}


def schedule(bank, amount, day, **accounts):
    number = bank.schedule(accounts["from"], accounts["to"], amount, day)
    return {"payment": number}


def cancel_payment(bank, payment):
    bank.cancel_payment(payment)
    return {}


def payments(bank):
    return {"payments": bank.payments()}


def set_daily_limit(bank, account, amount):
    return {"before": bank.set_daily_limit(account, amount)}


def set_fee(bank, kind, rate):
    return {"before": bank.set_fee(kind, rate)}


def interest(bank, rate):
    return {"paid": bank.pay_interest(rate), "left": bank.left(BANK_ACCOUNT)}


def hold(bank, account, amount):
    return {"hold": bank.hold(account, amount)}


def release(bank, hold):
    bank.release(hold)
    return {}


def capture(bank, hold):
    account = bank.capture(hold)
    return {"left": bank.left(account)}


def holds(bank, account):
    return {"holds": bank.holds(account)}


def available(bank, account):
    return {"available": bank.available(account)}


def balance(bank, account):
    return {"balance": bank.balance(account)}


def history(bank, account):
    return {"entries": bank.history(account)}


def accounts(bank):
    return {"accounts": bank.accounts()}


def summary(bank, day):
    return {"accounts": bank.summary(day)}


def total(bank):
    return {"total": bank.total()}


def audit(bank):
    return {"commands": [request["do"] for request in bank.recorded_requests()]}


def undo(bank):
    requests = bank.recorded_requests()
    if not requests:
        raise Refused("nothing_to_undo")
    bank.reset()
    for request in requests[:-1]:
        answer(bank, request)  # was accepted in this very state, so is again
    return {}


def batch(bank, commands):
    if any(request.get("do") in NOT_IN_BATCH for request in commands):
        raise Refused("bad_command")
    before = bank.snapshot()
    results = []
    for position, request in enumerate(commands):
        try:
            _, result = perform(bank, request)
        except Refused as refusal:
            bank.restore(before)
            raise Refused(refusal.code, at=position) from refusal
        results.append({"ok": True, **result})
    return {"results": results}


COMMANDS = {
    "open": Command(open_account, new_names=("account",)),
    "rename": Command(rename, new_names=("name",), lookups=("account",)),
    "deposit": Command(deposit, lookups=("account",), amounts=("amount",)),
    "withdraw": Command(
        withdraw, lookups=("account",), amounts=("amount",), takes_from="account"
    ),
    "transfer": Command(
        transfer, lookups=("from", "to"), amounts=("amount",), takes_from="from"
    ),
    "split": Command(
        split,
        lookups=("from",),
        recipients=("to",),
        amounts=("amount",),
        takes_from="from",
    ),
    "close": Command(close, lookups=("account",)),
    "freeze": Command(freeze, lookups=("account",)),
    "unfreeze": Command(unfreeze, lookups=("account",)),
    "set_owner": Command(set_owner, lookups=("account",), owners=("owner",)),
    "set_limit": Command(set_limit, lookups=("account",), limits=("limit",)),
    "set_minimum": Command(set_minimum, lookups=("account",), limits=("amount",)),
    "next_day": Command(next_day),
    "schedule": Command(
        schedule, lookups=("from", "to", "day"), amounts=("amount",)
    ),
    "cancel_payment": Command(cancel_payment, lookups=("payment",)),
    "payments": Command(payments, reads_only=True, lists="payments"),
    "set_daily_limit": Command(
        set_daily_limit, lookups=("account",), daily_limits=("amount",)
    ),
    "set_fee": Command(set_fee, fee_kinds=("kind",), rates=("rate",)),
    "interest": Command(interest, interest_rates=("rate",)),
    "hold": Command(hold, lookups=("account",), amounts=("amount",)),
    "release": Command(release, lookups=("hold",)),
    "capture": Command(capture, lookups=("hold",)),
    "holds": Command(holds, lookups=("account",), reads_only=True, lists="holds"),
    "available": Command(available, lookups=("account",), reads_only=True),
    "balance": Command(balance, lookups=("account",), reads_only=True),
    "history": Command(
        history, lookups=("account",), reads_only=True, lists="entries"
    ),
    "accounts": Command(accounts, reads_only=True, lists="accounts"),
    "total": Command(total, reads_only=True),
    "summary": Command(summary, lookups=("day",), reads_only=True, lists="accounts"),
    "audit": Command(audit, reads_only=True, lists="commands"),
    "undo": Command(undo, takes_back=True),
    "batch": Command(batch, lookups=("commands",)),
}


# How the fields of each kind in `Command` are checked, in the order of the errors.
READERS = (
    ("fee_kinds", fields.fee_kind),
    ("new_names", fields.new_name),
    ("owners", fields.owner),
    ("recipients", fields.recipients),
    ("amounts", fields.amount),
    ("limits", fields.limit),
    ("rates", fields.rate),
    ("interest_rates", fields.interest_rate),
    ("daily_limits", fields.daily_limit),
)


def find_command(name):
    # "do" may be any JSON value, including ones that cannot be a dict key.
    if not isinstance(name, str) or name not in COMMANDS:
        raise Refused("unknown_command")
    return COMMANDS[name]


def read_values(command, request):
    values = {}
    for kind, read in READERS:
        values.update({key: read(request[key]) for key in getattr(command, kind)})
    values.update({key: request[key] for key in command.lookups})
    return values


def read_first(command, request):
    """How many entries of the answer's list are wanted; None stands for all."""
    if command.lists and "first" in request:
        return fields.amount(request["first"])
    return None


def carry_out(bank, command, values, first):
    result = command.run(bank, **values)
    if command.takes_from:
        result["left"] = bank.left(values[command.takes_from])
    if command.lists:
        result[command.lists] = result[command.lists][:first]
    return result


def perform(bank, request):
    """Carries out a request without recording it; returns command and result."""
    name = request.get("do")
    command = find_command(name)
    values = read_values(command, request)
    first = read_first(command, request)
    bank.start_command(name, by=request.get("by"))
    return command, carry_out(bank, command, values, first)


def answer(bank, request):
    try:
        command, result = perform(bank, request)
        if not (command.reads_only or command.takes_back):
            bank.record_request(request)
    except Refused as refusal:
        return {"ok": False, "error": refusal.code, **refusal.details}
    return {"ok": True, **result}
