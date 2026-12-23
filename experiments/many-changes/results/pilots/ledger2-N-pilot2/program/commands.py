"""The commands there are and how one of them is run on the bank."""

from typing import Callable, NamedTuple

from bank import BANK
from errors import Refused
from fields import (
    check_amount,
    check_fee_kind,
    check_weights,
    check_zero_or_more,
    check_zero_or_more_or_null,
    clean_name,
    clean_name_or_null,
)


class Command(NamedTuple):
    """What a `do` runs, and which of its fields need which check.

    `run` gets the bank and the checked fields as keyword arguments and
    returns the fields of the answer besides "ok".

    `names_or_null` fields hold a name or None.

    `weighted` fields hold a list of `{"account": name, "weight": number}`;
    `run` gets it as pairs of name and weight.

    `unchecked` fields are passed on as they came: only the bank can judge
    them, as it knows the holds, the payments and the present day.

    `reads_only` marks a command that changes nothing; the audit leaves it out.

    `listing` is for a command that only reads and answers with a list: it names
    that answer field, which the request's `first` can then shorten.
    """

    run: Callable
    names: tuple = ()
    names_or_null: tuple = ()
    weighted: tuple = ()
    fee_kinds: tuple = ()
    amounts: tuple = ()
    zero_or_more: tuple = ()
    zero_or_more_or_null: tuple = ()
    unchecked: tuple = ()
    listing: str = None
    reads_only: bool = False


def open_account(bank, account):
    bank.open(account)
    return {}


def rename_account(bank, account, name):
    bank.rename(account, name)
    return {}


def close_account(bank, account):
    bank.close(account)
    return {}


def set_owner(bank, account, owner):
    return {"before": bank.set_owner(account, owner)}


def deposit(bank, account, amount):
    return {"balance": bank.deposit(account, amount)}


def withdraw(bank, account, amount):
    new_balance = bank.withdraw(account, amount)
    return {"balance": new_balance, "left": bank.available(account)}


def transfer(bank, amount, **accounts):
    # "from" is a Python keyword, so it cannot be a parameter name.
    source = accounts["from"]
    bank.transfer(source, accounts["to"], amount)
    return {"left": bank.available(source)}


def split(bank, to, amount, **accounts):
    source = accounts["from"]
    shares = bank.split(source, to, amount)
    return {"shares": shares, "left": bank.available(source)}


def interest(bank, rate):
    paid = bank.pay_interest(rate)
    return {"paid": paid, "left": bank.available(BANK)}


def balance(bank, account):
    return {"balance": bank.balance(account)}


def accounts(bank):
    return {"accounts": bank.accounts()}


def summary(bank, day):
    return {"accounts": bank.summary(day)}


def total(bank):
    return {"total": bank.total()}


def history(bank, account):
    return {"entries": bank.history(account)}


def audit(bank):
    return {"commands": bank.accepted_commands()}


def freeze(bank, account):
    bank.freeze(account)
    return {}


def unfreeze(bank, account):
    bank.unfreeze(account)
    return {}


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


def hold(bank, account, amount):
    return {"hold": bank.hold(account, amount)}


def release(bank, **numbers):
    # The field "hold" would hide the function `hold` as a parameter name.
    bank.release(numbers["hold"])
    return {}


def capture(bank, **numbers):
    account = bank.capture(numbers["hold"])
    return {"left": bank.available(account)}


def holds(bank, account):
    return {"holds": bank.holds(account)}


def available(bank, account):
    return {"available": bank.available_if_open(account)}


COMMANDS = {
    "open": Command(open_account, names=("account",)),
    "close": Command(close_account, names=("account",)),
    "set_owner": Command(set_owner, names=("account",), names_or_null=("owner",)),
    "rename": Command(rename_account, names=("account", "name")),
    "deposit": Command(deposit, names=("account",), amounts=("amount",)),
    "withdraw": Command(withdraw, names=("account",), amounts=("amount",)),
    "interest": Command(interest, amounts=("rate",)),
    "balance": Command(balance, names=("account",), reads_only=True),
    "transfer": Command(transfer, names=("from", "to"), amounts=("amount",)),
    "split": Command(
        split, names=("from",), weighted=("to",), amounts=("amount",)
    ),
    "accounts": Command(accounts, listing="accounts", reads_only=True),
    "total": Command(total, reads_only=True),
    "summary": Command(
        summary, unchecked=("day",), listing="accounts", reads_only=True
    ),
    "history": Command(
        history, names=("account",), listing="entries", reads_only=True
    ),
    "freeze": Command(freeze, names=("account",)),
    "unfreeze": Command(unfreeze, names=("account",)),
    "set_limit": Command(set_limit, names=("account",), zero_or_more=("limit",)),
    "set_minimum": Command(
        set_minimum, names=("account",), zero_or_more=("amount",)
    ),
    "set_fee": Command(set_fee, fee_kinds=("kind",), zero_or_more=("rate",)),
    "next_day": Command(next_day),
    "set_daily_limit": Command(
        set_daily_limit, names=("account",), zero_or_more_or_null=("amount",)
    ),
    "audit": Command(audit, listing="commands", reads_only=True),
    "hold": Command(hold, names=("account",), amounts=("amount",)),
    "release": Command(release, unchecked=("hold",)),
    "capture": Command(capture, unchecked=("hold",)),
    "holds": Command(holds, names=("account",), listing="holds", reads_only=True),
    "available": Command(available, names=("account",), reads_only=True),
    "schedule": Command(
        schedule, names=("from", "to"), amounts=("amount",), unchecked=("day",)
    ),
    "cancel_payment": Command(cancel_payment, unchecked=("payment",)),
    "payments": Command(payments, listing="payments", reads_only=True),
}


def find_command(do):
    # A `do` that is not text (a list, say) cannot be looked up in a dict.
    if not isinstance(do, str) or do not in COMMANDS:
        raise Refused("unknown_command")
    return COMMANDS[do]


def read_by(request):
    """Who gives the command, or None if it does not say."""
    return clean_name_or_null(request.get("by"))


def read_names(command, request):
    names = {key: clean_name(request[key]) for key in command.names}
    nullable = {
        key: clean_name_or_null(request[key]) for key in command.names_or_null
    }
    listed = {
        key: [clean_name(part["account"]) for part in request[key]]
        for key in command.weighted
    }
    return {**names, **nullable, **listed}


def read_numbers(command, request):
    amounts = {key: check_amount(request[key]) for key in command.amounts}
    others = {key: check_zero_or_more(request[key]) for key in command.zero_or_more}
    nullable = {
        key: check_zero_or_more_or_null(request[key])
        for key in command.zero_or_more_or_null
    }
    return {**amounts, **others, **nullable}


def read_weighted(command, request, names):
    """Pair the names of each `weighted` field with their checked weights."""
    return {
        key: list(zip(names[key], check_weights(request[key])))
        for key in command.weighted
    }


def read_limit(command, request):
    """How many list entries the request asks for; None stands for all."""
    if command.listing is None or "first" not in request:
        return None
    return check_amount(request["first"])


def run_command(bank, command, request):
    """Check the request's fields, run the command and shorten its list."""
    # The order of these checks is the order of errors: names, then numbers.
    names = read_names(command, request)
    kinds = {key: check_fee_kind(request[key]) for key in command.fee_kinds}
    bank.act_as(read_by(request))
    numbers = read_numbers(command, request)
    weighted = read_weighted(command, request, names)
    unchecked = {key: request[key] for key in command.unchecked}
    limit = read_limit(command, request)
    # The pairs of a `weighted` field take the place of its bare names.
    fields = {**names, **weighted, **kinds, **numbers, **unchecked}
    result = command.run(bank, **fields)
    if command.listing:
        result[command.listing] = result[command.listing][:limit]
    return result
