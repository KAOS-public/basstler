"""What each command does with the bank. `undo` is not among them: it is up to the session.

Errors are looked for in this order: unknown_command, nothing_to_undo (of `undo`),
bad_command (of `batch`),
bad_kind, bad_amount, then whatever the bank refuses
(unknown_account, unknown_hold, exists, reserved, same_account, closed, frozen, not_empty, insufficient).
"""

from bank import FEE_KINDS, Refused


def open_account(bank, command):
    bank.open(command["account"])
    return {}


def deposit(bank, command):
    return {"balance": bank.deposit(command["account"], read_amount(command), command["do"])}


def withdraw(bank, command):
    return {"balance": bank.withdraw(command["account"], read_amount(command), command["do"])}


def transfer(bank, command):
    bank.transfer(command["from"], command["to"], read_amount(command), command["do"])
    return {}


def hold(bank, command):
    return {"hold": bank.hold(command["account"], read_amount(command))}


def release(bank, command):
    bank.release(command["hold"])
    return {}


def capture(bank, command):
    bank.capture(command["hold"], command["do"])
    return {}


def available(bank, command):
    return {"available": bank.available(command["account"])}


def interest(bank, command):
    return {"paid": bank.pay_interest(read_whole(command, "rate", least=1), command["do"])}


def set_limit(bank, command):
    bank.set_limit(command["account"], read_limit(command))
    return {}


def set_fee(bank, command):
    bank.set_fee(read_kind(command), read_whole(command, "amount", least=0))
    return {}


def freeze(bank, command):
    bank.freeze(command["account"])
    return {}


def unfreeze(bank, command):
    bank.unfreeze(command["account"])
    return {}


def close(bank, command):
    bank.close(command["account"])
    return {}


def balance(bank, command):
    return {"balance": bank.balance(command["account"])}


def accounts(bank, command):
    return {"accounts": [{"account": account, "balance": cents} for account, cents in bank.accounts()]}


def total(bank, command):
    return {"total": bank.total()}


def history(bank, command):
    return {"entries": bank.history(command["account"])}


def audit(bank, command):
    return {"commands": bank.audit()}


def batch(bank, command):
    """Carries out the commands of a batch. After a refusal the earlier ones are still done: the session takes them back."""
    commands = command["commands"]
    if any(each["do"] in NOT_IN_A_BATCH for each in commands):
        raise Refused("bad_command")
    return {"results": [result_in_batch(bank, each, position) for position, each in enumerate(commands)]}


def result_in_batch(bank, command, position):
    """The answer to one command of a batch. It is not noted for the audit, which lists only the batch."""
    try:
        fields = find_handler(command["do"])(bank, command)
    except Refused as refusal:
        raise Refused(str(refusal), at=position) from refusal
    return {"ok": True, **fields}


COMMANDS = {"open": open_account, "deposit": deposit, "withdraw": withdraw, "transfer": transfer,
            "balance": balance, "history": history, "freeze": freeze, "unfreeze": unfreeze,
            "set_limit": set_limit, "set_fee": set_fee, "close": close, "audit": audit, "accounts": accounts, "total": total,
            "hold": hold, "release": release, "capture": capture, "available": available, "batch": batch,
            "interest": interest}
NOT_IN_A_BATCH = ("batch", "undo")
# these change nothing and are left out of the audit; every other command is listed in it once accepted
READ_ONLY = {"balance", "history", "audit", "accounts", "total", "available"}


def read_amount(command):
    return read_whole(command, "amount", least=1)


def read_limit(command):
    return read_whole(command, "limit", least=0)


def read_kind(command):
    kind = command["kind"]
    if kind not in FEE_KINDS:
        raise Refused("bad_kind")
    return kind


def read_whole(command, field, least):
    number = command[field]
    # type() rather than isinstance(): JSON true is a bool, which Python counts as an int
    if type(number) is not int or number < least:
        raise Refused("bad_amount")
    return number


def find_handler(name):
    if not isinstance(name, str) or name not in COMMANDS:
        raise Refused("unknown_command")
    return COMMANDS[name]


def carry_out(bank, command):
    """Carries out one command and returns the fields of its answer; a command that is refused raises `Refused`."""
    name = command["do"]
    fields = find_handler(name)(bank, command)
    if name not in READ_ONLY:
        bank.note_command(name)
    return fields
