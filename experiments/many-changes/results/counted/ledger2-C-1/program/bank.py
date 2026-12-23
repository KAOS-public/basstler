"""The accounts and the commands on them.

Each command declares in COMMANDS what its fields are. `Bank._checked` tests these declarations in the order in
which errors take precedence, so that a command itself only does its work. A closed account stays in the tables,
so that its name stays taken and its balance and history can still be read. Every change of a balance goes through
`Bank._change`, which records it in the history of the account and refuses to take money out of a frozen account.
`rename` moves all that is kept under the name of an account to the new name.
What happened to an account on a day is read from its history, for `summary` and, for the present day, the daily limit.
A planned payment is run by `next_day` through `Bank._run`, just like a `transfer` that is given then.
Money on hold stays in the balance, but `Bank._available` counts it as gone.
It counts the minimum of an account as gone too, and then ignores the credit limit. `set_minimum` asks for money
that is there, and nothing takes out more than is available, so an account with a minimum always holds it.
An account can have an owner. Each command declares in `changes` which accounts it takes money from, sets money of
aside or changes otherwise; `Bank._checked` lets it do that to an owned account only when the request is `by` the owner.
A fee goes to the account BANK, which always exists and never runs out of money.
BANK also pays the interest.
`Bank.answer` notes every accepted command that does not only read or undo. The audit lists their names, and `undo`
starts the bank afresh and gives it all of them but the last again, so no command needs a way back of its own.
`split` takes one amount and gives its shares to several accounts; it costs what one `transfer` of the amount costs.
A batch runs its commands one by one without noting them; when one is refused, the noted commands are replayed in the
same way, and the batch itself is noted only as a whole.
"""

from copy import deepcopy
from dataclasses import dataclass

from checks import Refused, check_amount, check_day, check_limit, check_reached_day, clean_name
from holds import Holds
from payments import Payments
from split import divide
from summary import day_summary

BANK = "bank"  # the account that exists from the start, gets the fees and may go below zero without limit
FEE_KINDS = ("withdraw", "transfer")  # the commands whose fee can be set
FEE_AS = {"split": "transfer"}  # per command without a rate of its own the command whose fee it costs
WHOLE_RATE = 10_000  # a rate is in hundredths of a percent: this one is the whole amount
NOT_IN_BATCH = ("batch", "undo")  # the commands that cannot be part of a batch


@dataclass(frozen=True)
class Command:
    """What one `do` runs, and which of its fields need which check."""

    run: object
    names: tuple = ()  # names the command gives: trimmed and length checked
    names_or_none: tuple = ()  # like names, but null is allowed too, for no name
    amounts: tuple = ()  # whole numbers of at least 1: amounts of money, and the rate of the interest
    from_zero: tuple = ()  # like amounts, but 0 is allowed
    limits_or_none: tuple = ()  # like from_zero, but null is allowed too, for no limit
    later_days: tuple = ()  # days that must be later than the present one
    reached_days: tuple = ()  # days from 1 up to the present one
    fee_kinds: tuple = ()  # must name a command of FEE_KINDS
    batches: tuple = ()  # lists of commands to run as one, none of them of NOT_IN_BATCH
    accounts: tuple = ()  # accounts that must exist, looked up exactly as written
    # lists of at least one {"account", "weight"}: each account is as one of `accounts` and must differ from those of
    # `distinct` and from the others in the list; each weight is as one of `amounts`
    weighted: tuple = ()
    live_holds: tuple = ()  # fields that must give the number of a hold that has not ended
    live_payments: tuple = ()  # fields that must give the number of a payment still to come
    new_accounts: tuple = ()  # account names that must be free
    not_bank: tuple = ()  # accounts that must not be BANK
    distinct: tuple = ()  # fields that must name different accounts
    answers_closed: bool = False  # it answers also for a closed account; every other command refuses one
    reads: bool = False  # it only reads, so it is not noted: the audit leaves it out and `undo` passes over it
    undoes: bool = False  # it takes back the last noted command, so there must be one; it is not noted itself
    listing: str = None  # for a command that only reads: the list in its answer, which `first` shortens
    # takes the bank and the request; the accounts the command takes from or changes, whose owners must be its `by`
    changes: object = lambda bank, given: ()


class Bank:
    def __init__(self):
        self._start()

    def _start(self):
        """Put the bank in the state it has before the first command."""
        self.balances = {}
        self.limits = {}  # per account how far its balance may go below zero
        self.minimums = {}  # per account how much must stay in it; above 0, its credit limit does not count
        self.histories = {}  # per account its entries, oldest first
        self.frozen = set()  # names of the accounts out of which no money may be taken
        self.closed = set()  # names of the closed accounts
        self.owners = {}  # per account the name of its owner; missing or None for no owner
        self.set_aside = Holds()
        self.day = 1
        self.planned = Payments()
        self.daily_limits = {}  # per account how much money may leave it in one day; missing or None for no limit
        self.last_number = 0  # of the entries of all accounts together
        self.kind = None  # what the entries of the running command are called
        self.accepted = []  # the requests of the accepted commands that do not only read or undo, oldest first
        self.rates = dict.fromkeys(FEE_KINDS, 0)  # per command its fee, in parts of WHOLE_RATE
        self.open_account({"account": BANK})

    def answer(self, request):
        try:
            fields = self._run(request)
        except Refused as refusal:
            return {"ok": False, "error": refusal.code, **refusal.more}
        command = COMMANDS[request["do"]]
        if not (command.reads or command.undoes):
            self.accepted.append(deepcopy(request))
        return {"ok": True, **fields}

    def _run(self, request):
        """Carry the command out without noting it; the fields of its answer, or Refused."""
        command = find_command(request["do"])
        given = self._checked(command, request)
        self.kind = request["do"]
        return _shortened(command, given, command.run(self, given))

    def _replay(self, requests):
        """Start afresh and give the bank these accepted commands again."""
        self._start()
        for request in requests:
            self.answer(request)

    def _checked(self, command, request):
        """The request with its names cleaned, after every check that the command declares."""
        given = dict(request)
        self._check_values(command, given)
        self._check_accounts(command, given)
        self._check_use(command, given)
        return given

    def _check_values(self, command, given):
        """The checks that need no account; cleans the given names in place."""
        if command.undoes:
            self._require_something_to_undo()
        for field in command.batches:
            _require_batchable(given[field])
        for field in command.weighted:
            _require_some(given[field])
        for field in command.fee_kinds:
            _require_fee_kind(given[field])
        for field in command.names:
            given[field] = clean_name(given[field])
        for field in command.names_or_none:
            given[field] = None if given[field] is None else clean_name(given[field])
        self._check_numbers(command, given)

    def _check_numbers(self, command, given):
        for amount in [given[field] for field in command.amounts] + _weights(command, given):
            check_amount(amount)
        for field in command.from_zero:
            check_amount(given[field], least=0)
        for field in command.limits_or_none:
            check_limit(given[field])
        if command.listing and "first" in given:
            check_amount(given["first"])
        for field in command.later_days:
            check_day(given[field], after=self.day)
        for field in command.reached_days:
            check_reached_day(given[field], today=self.day)

    def _check_accounts(self, command, given):
        for name in _accounts(command, given):
            self._require_account(name)
        for field in command.live_holds:
            self._require_live_hold(given[field])
        for field in command.live_payments:
            self._require_live_payment(given[field])
        for field in command.new_accounts:
            self._require_free(given[field])

    def _check_use(self, command, given):
        """Whether the accounts, which are known to exist, may be used as the command wants."""
        for field in command.not_bank:
            _require_not_reserved(given[field])
        _require_distinct([given[field] for field in command.distinct] + _weighted_accounts(command, given))
        if not command.answers_closed:
            for name in _accounts(command, given):
                self._require_not_closed(name)
        self._require_permission(command.changes(self, given), given.get("by"))

    def _require_something_to_undo(self):
        if not self.accepted:
            raise Refused("nothing_to_undo")

    def _require_account(self, name):
        if name not in self.balances:
            raise Refused("unknown_account")

    def _require_live_hold(self, number):
        if not self.set_aside.has(number):
            raise Refused("unknown_hold")

    def _require_live_payment(self, number):
        if not self.planned.has(number):
            raise Refused("unknown_payment")

    def _require_free(self, name):
        if name in self.balances:
            raise Refused("exists")

    def _require_not_closed(self, name):
        if name in self.closed:
            raise Refused("closed")

    def _require_permission(self, names, by):
        if any(self.owners.get(name) not in (None, by) for name in names):
            raise Refused("not_allowed")

    def open_account(self, given):
        self.balances[given["account"]] = 0
        self.limits[given["account"]] = 0
        self.minimums[given["account"]] = 0
        self.histories[given["account"]] = []
        return {}

    def deposit(self, given):
        self._change(given["account"], given["amount"])
        return self.balance(given)

    def withdraw(self, given):
        self._take_out(given["account"], given["amount"])
        return {**self.balance(given), **self._left(given["account"])}

    def transfer(self, given):
        self._take_out(given["from"], given["amount"], {given["to"]: given["amount"]})
        return self._left(given["from"])

    def split(self, given):
        parts, amount = given["to"], given["amount"]
        shares = divide(amount, [part["weight"] for part in parts])
        self._take_out(given["from"], amount, {part["account"]: share for part, share in zip(parts, shares)})
        return {"shares": shares, **self._left(given["from"])}

    def _available(self, name):
        """How much can be taken out of the account: credit adds to it, money set aside or kept in it does not count.

        An account with a minimum above 0 has no credit.

        None for BANK, out of which any amount can be taken.
        """
        if name == BANK:
            return None
        credit = 0 if self.minimums[name] else self.limits[name]
        return self.balances[name] + credit - self.minimums[name] - self.set_aside.total(name)

    def _require_unfrozen(self, name):
        if name in self.frozen:
            raise Refused("frozen")

    def _fee(self, name, amount):
        """What the running command costs the account `name` on top of amount, rounded up to whole cents."""
        if name == BANK:
            return 0
        return -(-amount * self.rates.get(FEE_AS.get(self.kind, self.kind), 0) // WHOLE_RATE)

    def _require_available(self, name, amount):
        available = self._available(name)
        if available is not None and amount > available:
            raise Refused("insufficient")

    def _taken_today(self, name):
        """The money that has left the account on the present day, without the fees."""
        return day_summary(self.histories[name], self.day)["out"]

    def _require_within_daily_limit(self, name, amount):
        limit = self.daily_limits.get(name)
        if limit is not None and self._taken_today(name) + amount > limit:
            raise Refused("over_daily_limit")

    def _take_out(self, name, amount, received=None):
        """Take amount and the fee out of the account; `received` says which accounts the command adds how much to."""
        received = received or {}
        fee = self._fee(name, amount)
        # everything is tested before the first change, so that a refusal leaves every balance as it was
        self._require_unfrozen(name)
        self._require_within_daily_limit(name, amount)
        self._require_available(name, amount + fee)
        self._change(name, -amount)
        for target, cents in received.items():
            self._change(target, cents)
        self._change(name, -fee, "fee")
        self._change(BANK, fee, "fee")

    def _change(self, name, amount, kind=None):
        """Add amount, negative when money leaves, to the balance and record it; a change of nothing is no entry.

        The entry is called `kind`, or like the running command.
        """
        if amount == 0:
            return
        if amount < 0:
            self._require_unfrozen(name)
        self.balances[name] += amount
        self.last_number += 1
        entry = {"number": self.last_number, "kind": kind or self.kind, "amount": amount, "balance": self.balances[name], "day": self.day}
        self.histories[name].append(entry)

    def _left(self, name):
        """The field that every command taking money out of an account adds to its answer."""
        return {"left": self._available(name)}

    def interest(self, given):
        owed = self._interest_owed(given["rate"])
        paid = sum(owed.values())
        if paid:  # paying nothing changes nothing, so a frozen BANK does not refuse that
            self._take_out(BANK, paid, owed)
        return {"paid": paid, **self._left(BANK)}

    def _interest_owed(self, rate):
        """Per account that earns interest its cents, rounded down, in the order of lists of accounts."""
        return {name: self.balances[name] * rate // WHOLE_RATE for name in self._listed_accounts() if self._earns_interest(name)}

    def _earns_interest(self, name):
        return name != BANK and self.balances[name] > 0

    def rename(self, given):
        old, new = given["account"], given["name"]
        # everything that is kept under the name of an account; a closed account is refused before this
        for table in (self.balances, self.limits, self.minimums, self.histories, self.daily_limits, self.owners):
            _move_key(table, old, new)
        _move_member(self.frozen, old, new)
        self.set_aside.rename(old, new)
        self.planned.rename(old, new)
        return {}

    def balance(self, given):
        return {"balance": self.balances[given["account"]]}

    def history(self, given):
        return {"entries": list(self.histories[given["account"]])}

    def audit(self, given):
        return {"commands": [request["do"] for request in self.accepted]}

    def undo(self, given):
        self._replay(self.accepted[:-1])
        return {}

    def batch(self, given):
        results = []
        for position, request in enumerate(given["commands"]):
            try:
                results.append({"ok": True, **self._run(request)})
            except Refused as refusal:
                self._replay(self.accepted)  # takes back what the commands before this one did
                raise Refused(refusal.code, at=position) from refusal
        return {"results": results}

    def accounts(self, given):
        names = self._listed_accounts()
        return {"accounts": [{"account": name, "balance": self.balances[name]} for name in names]}

    def _listed_accounts(self):
        """The names for every list of accounts: in their order, without the closed ones."""
        return sorted(self.balances.keys() - self.closed, key=account_order)

    def summary(self, given):
        day = given["day"]
        return {"accounts": [{"account": name, **day_summary(self.histories[name], day)} for name in self._listed_accounts()]}

    def total(self, given):
        return {"total": sum(self.balances.values())}

    def set_limit(self, given):
        name, limit = given["account"], given["limit"]
        if name != BANK and self.balances[name] + limit < self.set_aside.total(name):
            raise Refused("insufficient")
        before, self.limits[name] = self.limits[name], limit
        return {"before": before}

    def set_minimum(self, given):
        name, minimum = given["account"], given["amount"]
        # credit does not help here; a minimum of 0 asks for nothing, also when the balance is below zero
        if minimum and self.balances[name] - self.set_aside.total(name) < minimum:
            raise Refused("insufficient")
        before, self.minimums[name] = self.minimums[name], minimum
        return {"before": before}

    def set_daily_limit(self, given):
        name = given["account"]
        before, self.daily_limits[name] = self.daily_limits.get(name), given["amount"]
        return {"before": before}

    def next_day(self, given):
        self.day += 1
        return {"day": self.day, "failed": self._run_payments()}

    def _run_payments(self):
        """Try the payments of the present day; the number and the error of each that is refused and so dropped."""
        failed = []
        for number, payment in self.planned.take_due(self.day):
            # it needs no permission when its day comes, so it is given in the name of whoever owns the paying account
            owner = self.owners.get(payment["from"])
            try:
                self._run({"do": "transfer", **payment, "by": owner})
            except Refused as refusal:
                failed.append({"payment": number, "error": refusal.code})
        return failed

    def schedule(self, given):
        payment = {field: given[field] for field in ("from", "to", "amount", "day")}
        return {"payment": self.planned.add(payment)}

    def cancel_payment(self, given):
        self.planned.end(given["payment"])
        return {}

    def payments(self, given):
        return {"payments": self.planned.listed()}

    def set_fee(self, given):
        kind = given["kind"]
        before, self.rates[kind] = self.rates[kind], given["rate"]
        return {"before": before}

    def set_owner(self, given):
        name = given["account"]
        before, self.owners[name] = self.owners.get(name), given["owner"]
        return {"before": before}

    def freeze(self, given):
        self.frozen.add(given["account"])
        return {}

    def unfreeze(self, given):
        self.frozen.discard(given["account"])
        return {}

    def close(self, given):
        if self.balances[given["account"]] != 0 or self.set_aside.of(given["account"]):
            raise Refused("not_empty")
        self.closed.add(given["account"])
        self.planned.drop(given["account"])
        return {}

    def hold(self, given):
        name, amount = given["account"], given["amount"]
        self._require_available(name, amount)
        return {"hold": self.set_aside.add((name, amount))}

    def release(self, given):
        self.set_aside.end(given["hold"])
        return {}

    def capture(self, given):
        name, amount = self.set_aside.get(given["hold"])
        # tested before the hold ends, so that a refusal leaves it; after that the held money is there to take
        self._require_unfrozen(name)
        self._require_within_daily_limit(name, amount)
        self.set_aside.end(given["hold"])
        self._take_out(name, amount)
        return self._left(name)

    def holds(self, given):
        return {"holds": [{"hold": number, "amount": amount} for number, amount in self.set_aside.of(given["account"])]}

    def available(self, given):
        return {"available": self._available(given["account"])}


def _named(field):
    """What a command changes: the account that the field names."""
    return lambda bank, given: (given[field],)


def _holder(bank, given):
    """What a command on a hold changes: the account of the hold."""
    account, _ = bank.set_aside.get(given["hold"])
    return (account,)


def _payer(bank, given):
    """What a command on a planned payment changes: the account that would pay it."""
    return (bank.planned.get(given["payment"])["from"],)


def _closed_and_payers(bank, given):
    """What closing changes: the account, and each account with a planned payment to it, as that payment ends."""
    return (given["account"], *bank.planned.payers_to(given["account"]))


COMMANDS = {
    "open": Command(Bank.open_account, names=("account",), new_accounts=("account",)),
    "rename": Command(Bank.rename, names=("name",), accounts=("account",), new_accounts=("name",), not_bank=("account",), changes=_named("account")),
    "deposit": Command(Bank.deposit, amounts=("amount",), accounts=("account",)),
    "withdraw": Command(Bank.withdraw, amounts=("amount",), accounts=("account",), changes=_named("account")),
    "balance": Command(Bank.balance, accounts=("account",), answers_closed=True, reads=True),
    "transfer": Command(Bank.transfer, amounts=("amount",), accounts=("from", "to"), distinct=("from", "to"), changes=_named("from")),
    "split": Command(Bank.split, amounts=("amount",), accounts=("from",), weighted=("to",), distinct=("from",), changes=_named("from")),
    "history": Command(Bank.history, accounts=("account",), answers_closed=True, reads=True, listing="entries"),
    "set_owner": Command(Bank.set_owner, names_or_none=("owner",), accounts=("account",), changes=_named("account")),
    "freeze": Command(Bank.freeze, accounts=("account",), changes=_named("account")),
    "unfreeze": Command(Bank.unfreeze, accounts=("account",), changes=_named("account")),
    "set_limit": Command(Bank.set_limit, from_zero=("limit",), accounts=("account",), changes=_named("account")),
    "set_minimum": Command(Bank.set_minimum, from_zero=("amount",), accounts=("account",), not_bank=("account",), changes=_named("account")),
    "set_daily_limit": Command(Bank.set_daily_limit, limits_or_none=("amount",), accounts=("account",), not_bank=("account",), changes=_named("account")),
    "next_day": Command(Bank.next_day),
    "set_fee": Command(Bank.set_fee, fee_kinds=("kind",), from_zero=("rate",)),
    "audit": Command(Bank.audit, reads=True, listing="commands"),
    "accounts": Command(Bank.accounts, reads=True, listing="accounts"),
    "total": Command(Bank.total, reads=True),
    "summary": Command(Bank.summary, reached_days=("day",), reads=True, listing="accounts"),
    "close": Command(Bank.close, accounts=("account",), not_bank=("account",), changes=_closed_and_payers),
    "hold": Command(Bank.hold, amounts=("amount",), accounts=("account",), changes=_named("account")),
    "release": Command(Bank.release, live_holds=("hold",), changes=_holder),
    "capture": Command(Bank.capture, live_holds=("hold",), changes=_holder),
    "holds": Command(Bank.holds, accounts=("account",), reads=True, listing="holds"),
    "available": Command(Bank.available, accounts=("account",), reads=True),
    "undo": Command(Bank.undo, undoes=True),
    "batch": Command(Bank.batch, batches=("commands",)),
    "interest": Command(Bank.interest, amounts=("rate",)),
    "schedule": Command(Bank.schedule, amounts=("amount",), later_days=("day",), accounts=("from", "to"), distinct=("from", "to"), changes=_named("from")),
    "cancel_payment": Command(Bank.cancel_payment, live_payments=("payment",), changes=_payer),
    "payments": Command(Bank.payments, reads=True, listing="payments"),
}


def _parts(command, given):
    """The entries of all weighted lists of the request."""
    return [part for field in command.weighted for part in given[field]]


def _weights(command, given):
    return [part["weight"] for part in _parts(command, given)]


def _weighted_accounts(command, given):
    return [part["account"] for part in _parts(command, given)]


def _accounts(command, given):
    """Every account the request names that must exist."""
    return [given[field] for field in command.accounts] + _weighted_accounts(command, given)


def _require_some(parts):
    if not parts:
        raise Refused("bad_command")


def _move_key(table, old, new):
    if old in table:
        table[new] = table.pop(old)


def _move_member(names, old, new):
    if old in names:
        names.remove(old)
        names.add(new)


def account_order(name):
    """The sort key of every list of accounts: BANK first, then without regard to case, then by plain text."""
    return name != BANK, name.casefold(), name


def _shortened(command, given, fields):
    """The fields of the answer, with its list cut to the first `first` entries when the request asks for that."""
    if command.listing and "first" in given:
        return {**fields, command.listing: fields[command.listing][: given["first"]]}
    return fields


def _require_fee_kind(kind):
    # compared with a tuple, so a value that cannot be looked up in a table is refused like any other
    if kind not in FEE_KINDS:
        raise Refused("unknown_command")


def _require_batchable(requests):
    # compared with a tuple, so a `do` that cannot be looked up in a table gets to be refused as unknown
    if any(request["do"] in NOT_IN_BATCH for request in requests):
        raise Refused("bad_command")


def _require_not_reserved(name):
    if name == BANK:
        raise Refused("reserved")


def _require_distinct(names):
    if len(set(names)) < len(names):
        raise Refused("same_account")


def find_command(do):
    # a `do` that is not text cannot be a key of the table, and some such values cannot even be looked up
    if not isinstance(do, str) or do not in COMMANDS:
        raise Refused("unknown_command")
    return COMMANDS[do]
