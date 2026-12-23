"""The commands of the program.

Errors are answered in this order: unknown_command, nothing_to_undo, bad_command, bad_name, bad_amount, bad_day, unknown_account, unknown_hold,
unknown_payment, exists, reserved, same_account,
closed, frozen, not_empty, over_daily_limit,
insufficient; not_allowed stands directly after closed.
A command may carry `by`, the person who gives it; what only an owner may do hands it to the bank.
`Session` refuses unknown commands and carries out `undo` and `batch` itself, as those concern other commands. Each other command then checks the names it gives, after them its amounts, and only
then turns to the bank, which looks up accounts before it judges what may be done with them.
"""

from bank import HOUSE, Bank
from checks import given_name, later_day, past_day, whole_amount
from refusal import Refused
from shares import shares_by_weight
from summaries import day_summary


def how_many(command):
    """The `first` of a command that reads a list: how many entries to answer, None for all of them."""
    return whole_amount(command["first"]) if "first" in command else None


def open_account(bank, command):
    bank.open(given_name(command["account"]))
    return {}


def rename_account(bank, command):
    new = given_name(command["name"])
    bank.rename(command["account"], new, command.get("by"))
    return {}


def close_account(bank, command):
    bank.close(command["account"], command.get("by"))
    return {}


def deposit(bank, command):
    amount = whole_amount(command["amount"])
    return {"balance": bank.deposit(command["account"], amount, command["do"])}


def withdraw(bank, command):
    amount = whole_amount(command["amount"])
    name = command["account"]
    return {"balance": bank.withdraw(name, amount, command["do"], command.get("by")), "left": bank.left(name)}


def transfer(bank, command):
    amount = whole_amount(command["amount"])
    source = command["from"]
    bank.transfer(source, [(command["to"], amount)], command["do"], command.get("by"))
    return {"left": bank.left(source)}


def split(bank, command):
    parts = command["to"]
    if not isinstance(parts, list) or not parts:
        raise Refused("bad_command")
    amount = whole_amount(command["amount"])
    shares = shares_by_weight(amount, [whole_amount(part["weight"]) for part in parts])
    source = command["from"]
    targets = [part["account"] for part in parts]
    bank.transfer(source, list(zip(targets, shares)), command["do"], command.get("by"))
    return {"shares": shares, "left": bank.left(source)}


def set_limit(bank, command):
    limit = whole_amount(command["limit"], least=0)
    return {"before": bank.set_limit(command["account"], limit, command.get("by"))}


def set_fee(bank, command):
    kind = command["kind"]
    if kind not in FEE_KINDS:
        raise Refused("unknown_command")
    rate = whole_amount(command["rate"], least=0)
    return {"before": bank.set_fee(kind, rate)}


def set_daily_limit(bank, command):
    given = command["amount"]
    limit = None if given is None else whole_amount(given, least=0)
    return {"before": bank.set_daily_limit(command["account"], limit, command.get("by"))}


def set_minimum(bank, command):
    minimum = whole_amount(command["amount"], least=0)
    return {"before": bank.set_minimum(command["account"], minimum, command.get("by"))}


def set_owner(bank, command):
    given = command["owner"]
    owner = None if given is None else given_name(given)
    return {"before": bank.set_owner(command["account"], owner, command.get("by"))}


def next_day(bank, command):
    day, failed = bank.next_day()
    return {"day": day, "failed": failed}


def schedule(bank, command):
    amount = whole_amount(command["amount"])
    day = later_day(command["day"], bank.today())
    return {"payment": bank.schedule(command["from"], command["to"], amount, day, command.get("by"))}


def cancel_payment(bank, command):
    bank.cancel_payment(command["payment"], command.get("by"))
    return {}


def payments(bank, command):
    return {"payments": bank.payments()[:how_many(command)]}


def interest(bank, command):
    rate = whole_amount(command["rate"])
    paid = bank.pay_interest(rate, command["do"])
    return {"paid": paid, "left": bank.left(HOUSE)}


def freeze(bank, command):
    bank.freeze(command["account"], command.get("by"))
    return {}


def unfreeze(bank, command):
    bank.unfreeze(command["account"], command.get("by"))
    return {}


def hold(bank, command):
    amount = whole_amount(command["amount"])
    return {"hold": bank.hold(command["account"], amount, command.get("by"))}


def release(bank, command):
    bank.release(command["hold"], command.get("by"))
    return {}


def capture(bank, command):
    name = bank.capture(command["hold"], command["do"], command.get("by"))
    return {"left": bank.left(name)}


def holds(bank, command):
    count = how_many(command)
    return {"holds": bank.holds(command["account"])[:count]}


def available(bank, command):
    return {"available": bank.available(command["account"])}


def balance(bank, command):
    return {"balance": bank.balance(command["account"])}


def history(bank, command):
    count = how_many(command)
    return {"entries": bank.history(command["account"])[:count]}


def accounts(bank, command):
    names = bank.names()[:how_many(command)]
    return {"accounts": [{"account": name, "balance": bank.balance(name)} for name in names]}


def summary(bank, command):
    count = how_many(command)
    day = past_day(command["day"], bank.today())
    names = bank.names()[:count]
    return {"accounts": [{"account": name, **day_summary(bank.history(name), day)} for name in names]}


def total(bank, command):
    return {"total": sum(bank.balance(name) for name in bank.names())}


def audit(bank, command):
    return {"commands": bank.accepted()[:how_many(command)]}


COMMANDS = {"open": open_account, "rename": rename_account, "deposit": deposit, "withdraw": withdraw, "balance": balance,
            "transfer": transfer, "split": split, "history": history,
            "freeze": freeze, "unfreeze": unfreeze, "set_limit": set_limit, "set_fee": set_fee,
            "audit": audit, "accounts": accounts, "total": total,
            "close": close_account, "interest": interest,
            "hold": hold, "release": release, "capture": capture, "holds": holds, "available": available,
            "next_day": next_day, "set_daily_limit": set_daily_limit, "set_owner": set_owner,
            "set_minimum": set_minimum,
            "schedule": schedule, "cancel_payment": cancel_payment, "payments": payments,
            "summary": summary}

# The commands that can have a fee. A tuple, so that any JSON value can be looked for in it.
FEE_KINDS = ("withdraw", "transfer")

# The commands that only read. All others are noted for `audit` and `undo` once they are accepted.
READING = {"balance", "history", "audit", "accounts", "total", "holds", "available", "payments", "summary"}


# The commands that concern other commands: `Session` carries them out, and a batch cannot contain them.
NOT_IN_A_BATCH = ("batch", "undo")


def find_command(do):
    if not isinstance(do, str) or do not in COMMANDS:
        raise Refused("unknown_command")
    return COMMANDS[do]


class Session:
    """The bank of one run of the program, and the accepted commands that made it what it is.

    `undo` builds the bank anew from all of them but the last, and a refused batch from all of them, so both take back
    whatever any command did, as long as a command does the same every time it is given to the same bank.
    """

    def __init__(self):
        self._start()

    def _start(self):
        self._bank = Bank()
        self._changes = []

    def carry_out(self, command):
        """Carry out one command and return the fields of its answer."""
        do = command.get("do")
        if do == "undo":
            self._undo()
            return {}
        fields = self._batch(command["commands"]) if do == "batch" else self._run(command)
        if do not in READING:
            self._bank.note_accepted(do)
            self._changes.append(command)
        return fields

    def _run(self, command):
        """Run a command on the bank, without noting it."""
        return find_command(command.get("do"))(self._bank, command)

    def _batch(self, commands):
        """Run all commands of a batch or none of them."""
        if any(command.get("do") in NOT_IN_A_BATCH for command in commands):
            raise Refused("bad_command")
        results = []
        for at, command in enumerate(commands):
            try:
                results.append({"ok": True, **self._run(command)})
            except Refused as refusal:
                self._rebuild(self._changes)
                raise Refused(refusal.code, at) from refusal
        return {"results": results}

    def _undo(self):
        if not self._changes:
            raise Refused("nothing_to_undo")
        self._rebuild(self._changes[:-1])

    def _rebuild(self, changes):
        """Make the bank what these accepted commands make of a new one."""
        self._start()
        for command in changes:
            self.carry_out(command)


def answer(session, command):
    """Carry out one command and return the answer to it."""
    try:
        fields = session.carry_out(command)
    except Refused as refusal:
        place = {} if refusal.at is None else {"at": refusal.at}
        return {"ok": False, "error": refusal.code, **place}
    return {"ok": True, **fields}
