"""The commands: what each one takes and does, and how it is answered."""

from typing import Callable, NamedTuple, Optional

import fields
from bank import BANK, PROGRAM
from refusal import Refused

# Commands that a batch must not contain.
NOT_IN_BATCH = ("batch", "undo")


class Command(NamedTuple):
    # run(bank, request) returns the fields of the answer besides "ok".
    run: Callable
    # Fields that give a new name; fields that only look something up are not listed.
    new_names: tuple = ()
    # Fields that give a new name or are null, for none.
    optional_names: tuple = ()
    # Fields that hold an amount of money.
    amounts: tuple = ()
    # Fields that hold a limit, which unlike an amount may be 0.
    limits: tuple = ()
    # Fields that hold a daily limit, which may be 0 or null.
    daily_limits: tuple = ()
    # Fields that hold a fee rate, which may be 0.
    rates: tuple = ()
    # Fields that hold an interest rate, which must be at least 1.
    interest_rates: tuple = ()
    # Fields that list accounts with their weights, to divide an amount over.
    weighted_lists: tuple = ()
    # takes_from(bank, request) names the account that money is taken out of, asked before the
    # command runs; the answer then carries "left".
    takes_from: Optional[Callable] = None
    # For a command that only reads: the answer field holding a list, which "first" shortens.
    listing: Optional[str] = None
    # A command that only reads is neither listed by the audit nor taken back by undo.
    reads_only: bool = False
    # Set for undo, which changes things but is itself not noted.
    takes_back: bool = False


def account_in(field):
    """For `takes_from`: the account is named by this field of the request."""
    return lambda bank, request: request[field]


def account_of_hold(bank, request):
    """For `takes_from`: the account is the one of the hold."""
    return bank.hold_account(request["hold"])


def the_bank(bank, request):
    """For `takes_from`: the money always comes from the bank."""
    return BANK


def run_open(bank, request):
    bank.open(request["account"])
    return {}


def run_rename(bank, request):
    bank.rename(request["account"], request["name"], by=request.get("by"))
    return {}


def run_freeze(bank, request):
    bank.freeze(request["account"], by=request.get("by"))
    return {}


def run_unfreeze(bank, request):
    bank.unfreeze(request["account"], by=request.get("by"))
    return {}


def run_close(bank, request):
    bank.close(request["account"], by=request.get("by"))
    return {}


def run_hold(bank, request):
    return {"hold": bank.hold(request["account"], request["amount"], by=request.get("by"))}


def run_release(bank, request):
    bank.release(request["hold"], by=request.get("by"))
    return {}


def run_capture(bank, request):
    bank.capture(request["hold"], kind=request["do"], by=request.get("by"))
    return {}


def run_holds(bank, request):
    return {"holds": bank.holds(request["account"])}


def run_available(bank, request):
    return {"available": bank.available(request["account"])}


def run_set_limit(bank, request):
    before = bank.set_limit(request["account"], request["limit"], by=request.get("by"))
    return {"before": before}


def run_set_owner(bank, request):
    before = bank.set_owner(request["account"], request["owner"], by=request.get("by"))
    return {"before": before}


def run_set_daily_limit(bank, request):
    before = bank.set_daily_limit(request["account"], request["amount"], by=request.get("by"))
    return {"before": before}


def run_set_minimum(bank, request):
    before = bank.set_minimum(request["account"], request["amount"], by=request.get("by"))
    return {"before": before}


def run_next_day(bank, request):
    day = bank.next_day()
    return {"day": day, "failed": run_due_payments(bank)}


def run_due_payments(bank):
    """Try today's payments, each as a transfer command, and return those that are refused."""
    failed = []
    for number, payment in bank.take_due_payments():
        transfer = {
            "do": "transfer",
            "from": payment.source,
            "to": payment.target,
            "amount": payment.cents,
            # A planned payment needs no permission when its day comes.
            "by": PROGRAM,
        }
        try:
            performed(bank, COMMANDS["transfer"], transfer)
        except Refused as refusal:
            # A refusal changes nothing, so the payment is simply dropped.
            failed.append({"payment": number, "error": refusal.code})
    return failed


def run_schedule(bank, request):
    number = bank.schedule(
        request["from"], request["to"], request["amount"], request["day"], by=request.get("by")
    )
    return {"payment": number}


def run_cancel_payment(bank, request):
    bank.cancel_payment(request["payment"], by=request.get("by"))
    return {}


def run_payments(bank, request):
    return {"payments": bank.payments()}


def run_set_fee(bank, request):
    return {"before": bank.set_fee(request["kind"], request["rate"])}


def run_interest(bank, request):
    return {"paid": bank.pay_interest(request["rate"], kind=request["do"])}


def run_deposit(bank, request):
    balance = bank.deposit(request["account"], request["amount"], kind=request["do"])
    return {"balance": balance}


def run_withdraw(bank, request):
    balance = bank.withdraw(
        request["account"], request["amount"], kind=request["do"], by=request.get("by")
    )
    return {"balance": balance}


def run_balance(bank, request):
    return {"balance": bank.balance(request["account"])}


def run_accounts(bank, request):
    return {"accounts": bank.accounts()}


def run_summary(bank, request):
    return {"accounts": bank.summary(request["day"])}


def run_total(bank, request):
    return {"total": bank.total()}


def run_transfer(bank, request):
    bank.transfer(
        request["from"], request["to"], request["amount"], kind=request["do"], by=request.get("by")
    )
    return {}


def run_split(bank, request):
    shares = bank.split(
        request["from"], request["to"], request["amount"], kind=request["do"], by=request.get("by")
    )
    return {"shares": shares}


def run_history(bank, request):
    return {"entries": bank.history(request["account"])}


def run_audit(bank, request):
    return {"commands": bank.audit()}


def run_undo(bank, request):
    # Carrying out all but the last command again gives exactly the state from before it.
    carry_out_again(bank, bank.take_back_last())
    return {}


def run_batch(bank, request):
    inner = request["commands"]
    # Looked at before any of them runs, so this comes before any refusal of a single one.
    if any(each.get("do") in NOT_IN_BATCH for each in inner):
        raise Refused("bad_command")
    results = []
    for position, each in enumerate(inner):
        try:
            result = performed(bank, find_command(each.get("do")), each)
        except Refused as refusal:
            # Only the commands before the batch are noted, so this takes back its changes.
            carry_out_again(bank, bank.take_back_all())
            raise Refused(refusal.code, at=position)
        results.append(accepted_answer(result))
    return {"results": results}


COMMANDS = {
    "open": Command(run_open, new_names=("account",)),
    "rename": Command(run_rename, new_names=("name",)),
    "deposit": Command(run_deposit, amounts=("amount",)),
    "withdraw": Command(run_withdraw, amounts=("amount",), takes_from=account_in("account")),
    "balance": Command(run_balance, reads_only=True),
    "transfer": Command(run_transfer, amounts=("amount",), takes_from=account_in("from")),
    "split": Command(
        run_split, amounts=("amount",), weighted_lists=("to",), takes_from=account_in("from")
    ),
    "history": Command(run_history, listing="entries", reads_only=True),
    "freeze": Command(run_freeze),
    "unfreeze": Command(run_unfreeze),
    "close": Command(run_close),
    "hold": Command(run_hold, amounts=("amount",)),
    "release": Command(run_release),
    "capture": Command(run_capture, takes_from=account_of_hold),
    "holds": Command(run_holds, listing="holds", reads_only=True),
    "available": Command(run_available, reads_only=True),
    "set_limit": Command(run_set_limit, limits=("limit",)),
    "set_owner": Command(run_set_owner, optional_names=("owner",)),
    "set_daily_limit": Command(run_set_daily_limit, daily_limits=("amount",)),
    "set_minimum": Command(run_set_minimum, limits=("amount",)),
    "next_day": Command(run_next_day),
    "schedule": Command(run_schedule, amounts=("amount",)),
    "cancel_payment": Command(run_cancel_payment),
    "payments": Command(run_payments, listing="payments", reads_only=True),
    "set_fee": Command(run_set_fee, rates=("rate",)),
    "interest": Command(run_interest, interest_rates=("rate",), takes_from=the_bank),
    "accounts": Command(run_accounts, listing="accounts", reads_only=True),
    "total": Command(run_total, reads_only=True),
    "summary": Command(run_summary, listing="accounts", reads_only=True),
    "audit": Command(run_audit, listing="commands", reads_only=True),
    "undo": Command(run_undo, takes_back=True),
    "batch": Command(run_batch),
}


def find_command(do):
    # "do" may be any JSON value, also one that cannot be a dict key.
    if not isinstance(do, str) or do not in COMMANDS:
        raise Refused("unknown_command")
    return COMMANDS[do]


def asks_for_first(command, request):
    """Whether the list in the answer is to be shortened."""
    return command.listing is not None and "first" in request


def checked(command, request):
    """Return the request with its values checked: all names first, then all numbers."""
    values = dict(request)
    for field in command.new_names:
        values[field] = fields.given_name(values[field])
    for field in command.optional_names:
        values[field] = fields.given_name_or_none(values[field])
    for field in command.amounts:
        values[field] = fields.amount(values[field])
    for field in command.weighted_lists:
        values[field] = fields.weighted_accounts(values[field])
    for field in command.limits:
        values[field] = fields.limit(values[field])
    for field in command.daily_limits:
        values[field] = fields.daily_limit(values[field])
    for field in command.rates:
        values[field] = fields.rate(values[field])
    for field in command.interest_rates:
        values[field] = fields.interest_rate(values[field])
    if asks_for_first(command, values):
        values["first"] = fields.count(values["first"])
    return values


def performed(bank, command, request):
    """Run the command, without noting it, and return the fields of its answer besides "ok"."""
    values = checked(command, request)
    # Asked before the command runs: a capture ends the hold that names the account.
    payer = command.takes_from(bank, values) if command.takes_from else None
    result = command.run(bank, values)
    if command.takes_from:
        result["left"] = bank.left(payer)
    if asks_for_first(command, values):
        result[command.listing] = result[command.listing][:values["first"]]
    return result


def carried_out(bank, command, request):
    """Perform the command and note it, unless it only reads or is undo."""
    result = performed(bank, command, request)
    # Reached only by an accepted command: a refusal has been raised before.
    if not (command.reads_only or command.takes_back):
        bank.note_accepted(request)
    return result


def carry_out_again(bank, requests):
    """Carry out requests that were accepted before, in their order."""
    for request in requests:
        carried_out(bank, find_command(request["do"]), request)


def accepted_answer(result):
    return {"ok": True, **result}


def answer(bank, request):
    try:
        command = find_command(request.get("do"))
        result = carried_out(bank, command, request)
    except Refused as refusal:
        return {"ok": False, "error": refusal.code, **refusal.details}
    return accepted_answer(result)
