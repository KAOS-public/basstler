"""Accounts with money, kept in memory. All money is in whole cents.

When several errors apply, the first in this order is answered:
unknown_command, nothing_to_undo, bad_command, bad_name, bad_amount, bad_day,
unknown_account, unknown_hold, unknown_payment, exists, reserved, same_account,
closed, not_allowed, frozen, not_empty, over_daily_limit, insufficient.
Each command therefore makes its checks in that order.

Every command that takes money out of an account also answers with `left`: how
much could still be taken out of that account afterwards.

A part of an amount is rounded to whole cents against the holder of the account:
what the holder gets is rounded down, what the holder has to pay is rounded up.
`split` is the exception: the shares add up to the amount, so the cents that
rounding down leaves over are handed out by `split_by_weight`.

Balances are changed only by Bank._change, which records every change in the
history. A command hands it all its changes at once, the one the money leaves
first. A refused command changes nothing, so Bank._change checks all of them
before it makes the first one, and a command makes its own checks before that.
It refuses to change a closed account, to take money out of a frozen one or out
of one whose owner has not given the command, to let
more leave an account than its daily limit allows or to take out more money than
it has, so a command that changes balances has to check none of these itself.

A hold sets money aside until it is released or captured. How much money an
account has is only answered by Bank._funds, which counts the holds as already
gone. Every decision about whether there is enough money has to ask it. A frozen
or closed account has none that is free to be used. What can be taken out of an account now, as answers
give it, is Bank._available: the funds, but no more than the daily limit still
allows. A hold takes nothing out, so the daily limit does not restrict it.

The daily limit of an account restricts how much money may leave it on one day.
Bank._record counts everything that leaves, fees excepted, whether or not a
limit is set.

A closed account only answers the commands that only read it, and its name stays
taken. Every other command that changes something about an account and does not
hand it to Bank._change looks it up with Bank._in_use, which refuses a closed one
and one whose owner has not given the command. Whatever
is planned for a later time has to be dropped by Bank._close if the account to be
closed is on either side of it.

A planned payment is a transfer for a later day. `next_day` carries out those of
the new day with Bank._transfer, so that all that holds for a transfer holds for
them. One that is refused is dropped and answered in `failed`.

An account may have an owner. Then only a command whose `by` is that owner may
take money out of it or change anything about it; putting money in and reading
are free to all. Bank._change and Bank._in_use check this with
Bank._check_allowed; a command that uses neither for an account it affects has to
ask that itself. The commands in WHOLE_PROGRAM need no permission, and so neither
do the planned payments that `next_day` carries out.

A balance may go below zero, but never further than the limit of its account.
While the minimum of an account is above 0, its limit does not count and the
minimum has to stay in it. Bank._floor answers which of the two holds. As no
change can take a balance below that, an account with a minimum is never empty.
The account BANK is there from the start and is the exception: it always has
enough money, so no limit holds for it, and `left` is null for it.

A command whose kind has a fee rate also costs the account the money leaves a
fee, which goes to BANK. Bank._change adds it, so no command has to. BANK itself
pays none. A kind in FEE_KINDS has no rate of its own and costs the fee of the
kind given there.

Every command whose name begins with `set_` answers with `before`, the value
that was valid until then. Such a command stores its value with `_replace`,
which gives that answer.

The history lists its entries oldest first. Every other list of things that have
a number begins with the highest number. Every list of accounts begins with BANK,
has the others sorted by `name_order` and leaves out closed accounts: it takes
its names from Bank._listed_names. Every command that only reads and answers with a list cuts it
short as `first_wanted` says.

An account is known by its name, so whatever refers to an account has to be
moved to the new name by Bank._move when it is renamed. The kept commands are the
exception: they keep the old name, as `undo` carries them out in their order.

Bank.handle keeps every accepted command, except those that only read and
`undo`. A new command that only reads belongs in Bank._readers, every other one
in Bank._writers.

`undo` starts over and carries out the kept commands again, all but the last one.
So everything a command can change has to be set up in Bank._start_over, and what
a command does may depend on nothing but that and the command itself.

`batch` carries out its commands one after the other and is kept as one command.
When one of them is refused, the bank starts over and carries out the commands
kept before the batch, which takes back what the batch had done so far.
"""

import collections
import copy
import itertools
import math

MAX_NAME_LENGTH = 12
BANK = "bank"
# Rates are in hundredths of a percent.
RATE_SCALE = 10_000
# The kinds that cost the fee of another kind.
FEE_KINDS = {"split": "transfer"}
# The commands about the whole program, which need no owner's permission.
WHOLE_PROGRAM = frozenset({"set_fee", "interest", "next_day", "undo"})
# Stands for the giver of such a command: it is allowed to do anything.
PROGRAM = object()


def valid_owner(value):
    """The owner a command gives; None stands for no owner."""
    if value is not None and not isinstance(value, str):
        raise Refused("bad_name")
    return value


Hold = collections.namedtuple("Hold", "account amount")
Payment = collections.namedtuple("Payment", "source target amount day")


class Refused(Exception):
    """A command that is not accepted; the argument is the error code.

    `fields` are what the answer holds besides the code.
    """

    def __init__(self, error, **fields):
        super().__init__(error)
        self.fields = fields


def new_name(text):
    """The name a command gives, without the blanks around it."""
    name = text.strip()
    if not 1 <= len(name) <= MAX_NAME_LENGTH:
        raise Refused("bad_name")
    return name


def valid_amount(value, least=1):
    # type() rather than isinstance(): JSON true is a bool, which is an int.
    if type(value) is not int or value < least:
        raise Refused("bad_amount")
    return value


def look_up(numbered, number, error):
    """The entry with the number a command gives; `error` if there is none."""
    # type(): true and 1.0 would otherwise be found as the number 1.
    if type(number) is not int or number not in numbered:
        raise Refused(error)
    return numbered[number]


def part_to_pay(amount, rate):
    """The part of an amount the holder has to pay, rounded up to whole cents."""
    # Whole numbers only: a float would be inexact for large amounts.
    return -(-amount * rate // RATE_SCALE)


def part_to_get(amount, rate):
    """The part of an amount the holder gets, rounded down to whole cents."""
    return amount * rate // RATE_SCALE


def split_by_weight(amount, weights):
    """Divide an amount by weight into whole cents, in the order of `weights`.

    Each share is rounded down. The cents left over go, one each, to the shares
    that lost the most by rounding, and to the earlier one when they lost the same.
    """
    total = sum(weights)
    # Whole numbers only, as in part_to_pay.
    parts = [divmod(amount * weight, total) for weight in weights]
    shares = [share for share, _ in parts]
    # sorted() keeps the earlier of two that lost the same in front.
    by_loss = sorted(range(len(parts)), key=lambda index: -parts[index][1])
    for index in by_loss[: amount - sum(shares)]:
        shares[index] += 1
    return shares


def _leaving(kind, amount):
    """What a booking counts towards the daily limit."""
    return 0 if kind == "fee" else max(-amount, 0)


def _day_summary(name, entries, day):
    """What the history of an account says about one day."""
    earlier = [entry for entry in entries if entry["day"] < day]
    of_day = [entry for entry in entries if entry["day"] == day]
    start = earlier[-1]["balance"] if earlier else 0
    return {
        "account": name,
        "start": start,
        **_money_moved(of_day),
        "end": of_day[-1]["balance"] if of_day else start,
    }


def _money_moved(entries):
    """What came in, what left and what was paid in fees, none of them negative."""
    amounts = [(entry["kind"], entry["amount"]) for entry in entries]
    return {
        "in": sum(max(amount, 0) for _, amount in amounts),
        # What leaves without being a fee is also what the daily limit counts.
        "out": sum(_leaving(kind, amount) for kind, amount in amounts),
        # The fees BANK receives are money that comes in, not fees it paid.
        "fees": sum(
            max(-amount, 0) for kind, amount in amounts if kind == "fee"
        ),
    }


def _replace(values, key, value):
    """Store a new value and answer with the one it takes the place of."""
    before = values[key]
    values[key] = value
    return {"before": before}


def name_order(name):
    """The sort key of account names: upper and lower case count only in a tie."""
    return name.casefold(), name


def list_order(name):
    """The sort key of lists of accounts: BANK first, then by `name_order`."""
    return name != BANK, name_order(name)


def first_wanted(command):
    """How many entries of a list are asked for; None stands for all of them."""
    if "first" not in command:
        return None
    return valid_amount(command["first"])


class Bank:
    def __init__(self):
        self._readers = {
            "balance": self._balance,
            "history": self._history,
            "audit": self._audit,
            "accounts": self._accounts,
            "total": self._total,
            "holds": self._list_holds,
            "available": self._report_available,
            "payments": self._list_payments,
            "summary": self._summary,
        }
        self._writers = {
            "open": self._open,
            "close": self._close,
            "rename": self._rename,
            "deposit": self._deposit,
            "withdraw": self._withdraw,
            "transfer": self._transfer,
            "split": self._split,
            "freeze": self._freeze,
            "unfreeze": self._unfreeze,
            "set_limit": self._set_limit,
            "set_fee": self._set_fee,
            "hold": self._hold,
            "release": self._release,
            "capture": self._capture,
            "batch": self._batch,
            "interest": self._interest,
            "next_day": self._next_day,
            "set_daily_limit": self._set_daily_limit,
            "set_minimum": self._set_minimum,
            "set_owner": self._set_owner,
            "schedule": self._schedule,
            "cancel_payment": self._cancel_payment,
        }
        self._commands = {**self._readers, **self._writers, "undo": self._undo}
        self._start_over()

    def _start_over(self):
        """Set up everything commands can change, as it is before the first one."""
        self._balances = {}
        self._entries = {}
        self._limits = {}
        self._daily_limits = {}
        self._minimums = {}
        self._owners = {}
        # Who gives the command that is being carried out.
        self._giver = None
        self._day = 1
        # What has left each account today, without fees.
        self._left_today = collections.Counter()
        self._frozen = set()
        self._closed = set()
        self._fee_rates = {"withdraw": 0, "transfer": 0}
        self._entry_numbers = itertools.count(1)
        # The holds that have not ended, by number, in the order of their numbers.
        self._holds = {}
        self._hold_numbers = itertools.count(1)
        # The payments still to come, by number, in the order of their numbers.
        self._payments = {}
        self._payment_numbers = itertools.count(1)
        self._accepted = []
        self._add_account(BANK)

    def handle(self, command):
        """Carry out one command and return its answer."""
        try:
            answer = self._carry_out(command)
        except Refused as refusal:
            return {"ok": False, "error": str(refusal), **refusal.fields}
        self._keep(command)
        return answer

    def _carry_out(self, command):
        """The answer to an accepted command, which is not kept here."""
        handler = self._handler(command["do"])
        self._giver = self._giver_of(command)
        fields = handler(command)
        return {"ok": True, **fields}

    def _handler(self, do):
        # A list or object as `do` cannot be used as a dictionary key.
        if not isinstance(do, str) or do not in self._commands:
            raise Refused("unknown_command")
        return self._commands[do]

    def _giver_of(self, command):
        if command["do"] in WHOLE_PROGRAM:
            return PROGRAM
        return command.get("by")

    def _keep(self, command):
        """Keep an accepted command for the audit and for `undo`."""
        if command["do"] in self._writers:
            # Deep: a batch holds further commands.
            self._accepted.append(copy.deepcopy(command))

    def _undo(self, command):
        if not self._accepted:
            raise Refused("nothing_to_undo")
        self._replay(self._accepted[:-1])
        return {}

    def _replay(self, commands):
        """Start over and carry out commands that were accepted before."""
        self._start_over()
        for kept in commands:
            self.handle(kept)

    def _batch(self, command):
        commands = command["commands"]
        if any(each["do"] in ("batch", "undo") for each in commands):
            raise Refused("bad_command")
        results = []
        for position, each in enumerate(commands):
            try:
                results.append(self._carry_out(each))
            except Refused as refusal:
                self._replay(self._accepted)
                raise Refused(str(refusal), at=position)
        return {"results": results}

    def _existing(self, account):
        """Look up an account by exactly the text given."""
        if account not in self._balances:
            raise Refused("unknown_account")
        return account

    def _in_use(self, account):
        """Look up an account that the command is to change."""
        self._check_not_closed([self._existing(account)])
        self._check_allowed([account])
        return account

    def _in_use_but_not_bank(self, account):
        """Like _in_use, for a command that is refused for BANK."""
        if self._existing(account) == BANK:
            raise Refused("reserved")
        return self._in_use(account)

    def _open(self, command):
        name = new_name(command["account"])
        if name in self._balances:
            raise Refused("exists")
        self._add_account(name)
        return {}

    def _add_account(self, name):
        self._balances[name] = 0
        self._entries[name] = []
        self._limits[name] = 0
        self._daily_limits[name] = None
        self._minimums[name] = 0
        self._owners[name] = None

    def _close(self, command):
        account = self._in_use_but_not_bank(command["account"])
        self._check_not_frozen([account])
        if self._balances[account] != 0 or self._held(account):
            raise Refused("not_empty")
        self._drop_payments(account)
        self._closed.add(account)
        return {}

    def _rename(self, command):
        name = new_name(command["name"])
        account = self._existing(command["account"])
        if name in self._balances:
            raise Refused("exists")
        if account == BANK:
            raise Refused("reserved")
        self._in_use(account)
        self._move(account, name)
        return {}

    def _move(self, old, new):
        """Let all that refers to the account `old` refer to `new` instead."""
        for values in (
            self._balances,
            self._entries,
            self._limits,
            self._daily_limits,
            self._minimums,
            self._owners,
        ):
            values[new] = values.pop(old)
        # These two only know the accounts that they hold something about.
        self._left_today[new] = self._left_today.pop(old, 0)
        if old in self._frozen:
            self._frozen.remove(old)
            self._frozen.add(new)
        self._move_holds(old, new)
        self._move_payments(old, new)

    def _move_holds(self, old, new):
        for number, hold in self._holds.items():
            if hold.account == old:
                self._holds[number] = hold._replace(account=new)

    def _move_payments(self, old, new):
        names = {old: new}
        for number, payment in self._payments.items():
            self._payments[number] = payment._replace(
                source=names.get(payment.source, payment.source),
                target=names.get(payment.target, payment.target),
            )

    def _deposit(self, command):
        amount = valid_amount(command["amount"])
        account = self._existing(command["account"])
        self._change(command["do"], {account: amount})
        return self._balance(command)

    def _withdraw(self, command):
        amount = valid_amount(command["amount"])
        account = self._existing(command["account"])
        self._change(command["do"], {account: -amount})
        return {**self._balance(command), **self._left(account)}

    def _transfer(self, command):
        amount = valid_amount(command["amount"])
        source, target = self._two_accounts(command)
        self._change(command["do"], {source: -amount, target: amount})
        return self._left(source)

    def _two_accounts(self, command):
        """The accounts a transfer is from and to."""
        source = self._existing(command["from"])
        target = self._existing(command["to"])
        if source == target:
            raise Refused("same_account")
        return source, target

    def _split(self, command):
        amount = valid_amount(command["amount"])
        receivers = command["to"]
        if not receivers:
            raise Refused("bad_command")
        weights = [valid_amount(each["weight"]) for each in receivers]
        source, targets = self._split_accounts(command)
        shares = split_by_weight(amount, weights)
        received = dict(zip(targets, shares))
        self._change(command["do"], {source: -amount, **received})
        return {"shares": shares, **self._left(source)}

    def _split_accounts(self, command):
        """The account a split is from and those it is to."""
        source = self._existing(command["from"])
        targets = [self._existing(each["account"]) for each in command["to"]]
        if len({source, *targets}) <= len(targets):
            raise Refused("same_account")
        return source, targets

    def _schedule(self, command):
        amount = valid_amount(command["amount"])
        day = self._later_day(command["day"])
        source, target = self._two_accounts(command)
        self._check_not_closed([source, target])
        self._check_allowed([source])
        number = next(self._payment_numbers)
        self._payments[number] = Payment(source, target, amount, day)
        return {"payment": number}

    def _later_day(self, day):
        # type(): a day is a whole number, and true is none.
        if type(day) is not int or day <= self._day:
            raise Refused("bad_day")
        return day

    def _cancel_payment(self, command):
        payment = look_up(self._payments, command["payment"], "unknown_payment")
        self._in_use(payment.source)
        del self._payments[command["payment"]]
        return {}

    def _drop_payments(self, account):
        """Drop the payments from or to the account."""
        self._payments = {
            number: payment
            for number, payment in self._payments.items()
            if account not in (payment.source, payment.target)
        }

    def _run_due_payments(self):
        """Carry out the payments of today; answer with those that are refused."""
        due = [
            number
            for number, payment in self._payments.items()
            if payment.day == self._day
        ]
        failed = []
        for number in due:
            try:
                self._pay(self._payments.pop(number))
            except Refused as refusal:
                failed.append({"payment": number, "error": str(refusal)})
        return failed

    def _pay(self, payment):
        """Carry out a planned payment as the command `transfer`."""
        self._transfer(
            {
                "do": "transfer",
                "from": payment.source,
                "to": payment.target,
                "amount": payment.amount,
            }
        )

    def _list_payments(self, command):
        first = first_wanted(command)
        payments = [
            {
                "payment": number,
                "from": payment.source,
                "to": payment.target,
                "amount": payment.amount,
                "day": payment.day,
            }
            for number, payment in reversed(self._payments.items())
        ]
        return {"payments": payments[:first]}

    def _interest(self, command):
        rate = valid_amount(command["rate"])
        interest = self._interest_due(rate)
        paid = sum(interest.values())
        self._change(command["do"], {BANK: -paid, **interest})
        return {"paid": paid, **self._left(BANK)}

    def _interest_due(self, rate):
        """What each account gets, in the order of lists."""
        return {
            name: part_to_get(self._balances[name], rate)
            for name in self._listed_names()
            if name != BANK and self._balances[name] > 0
        }

    def _hold(self, command):
        amount = valid_amount(command["amount"])
        account = self._in_use(command["account"])
        self._check_not_frozen([account])
        self._check_funds(account, amount)
        number = next(self._hold_numbers)
        self._holds[number] = Hold(account, amount)
        return {"hold": number}

    def _open_hold(self, number):
        """Look up a hold that has not ended."""
        return look_up(self._holds, number, "unknown_hold")

    def _release(self, command):
        hold = self._open_hold(command["hold"])
        self._in_use(hold.account)
        del self._holds[command["hold"]]
        return {}

    def _capture(self, command):
        number = command["hold"]
        hold = self._open_hold(number)
        self._change(command["do"], {hold.account: -hold.amount}, ending=number)
        del self._holds[number]
        return self._left(hold.account)

    def _held(self, account, ending=None):
        """The sum of the holds on the account, leaving out the one ending now."""
        return sum(
            hold.amount
            for number, hold in self._holds.items()
            if hold.account == account and number != ending
        )

    def _unheld(self, account, ending=None):
        """The balance without what is set aside by holds."""
        return self._balances[account] - self._held(account, ending)

    def _floor(self, account):
        """What the unheld balance of the account may not go below."""
        return self._minimums[account] or -self._limits[account]

    def _change(self, kind, changes, ending=None):
        """Make all changes and their fee, or none of them.

        `changes` maps each account to an amount. Money that leaves is negative.
        An amount of zero changes nothing. `ending` is the number of a hold that
        ends with this change, so that its money can be used for it.
        """
        bookings = [(kind, account, amount) for account, amount in changes.items()]
        bookings += self._fee_bookings(kind, changes)
        bookings = [booking for booking in bookings if booking[2]]
        # Also an account whose amount is zero is named by the command.
        self._check_not_closed(changes)
        losing = [account for _, account, amount in bookings if amount < 0]
        self._check_allowed(losing)
        self._check_not_frozen(losing)
        self._check_daily_limit(bookings)
        self._check_covered(bookings, ending)
        for booking in bookings:
            self._record(*booking)

    def _fee_bookings(self, kind, changes):
        """The bookings of the fee; the first of `changes` is the one to pay."""
        payer, amount = next(iter(changes.items()))
        rate_kind = FEE_KINDS.get(kind, kind)
        if rate_kind not in self._fee_rates or payer == BANK:
            return []
        fee = part_to_pay(-amount, self._fee_rates[rate_kind])
        return [("fee", payer, -fee), ("fee", BANK, fee)]

    def _check_not_closed(self, accounts):
        if not self._closed.isdisjoint(accounts):
            raise Refused("closed")

    def _check_allowed(self, accounts):
        """Refuse if the giver of the command may not act for one of them."""
        if self._giver is PROGRAM:
            return
        if any(self._owners[name] not in (None, self._giver) for name in accounts):
            raise Refused("not_allowed")

    def _check_not_frozen(self, accounts):
        if not self._frozen.isdisjoint(accounts):
            raise Refused("frozen")

    def _check_daily_limit(self, bookings):
        for kind, account, amount in bookings:
            if _leaving(kind, amount) > self._left_of_daily_limit(account):
                raise Refused("over_daily_limit")

    def _check_covered(self, bookings, ending):
        totals = collections.Counter()
        for _, account, amount in bookings:
            totals[account] += amount
        for account, total in totals.items():
            self._check_funds(account, -total, ending)

    def _check_funds(self, account, amount, ending=None):
        if amount > self._funds(account, ending):
            raise Refused("insufficient")

    def _record(self, kind, account, amount):
        """Change one balance and add it to the history; only for _change."""
        self._balances[account] += amount
        self._left_today[account] += _leaving(kind, amount)
        self._entries[account].append(
            {
                "number": next(self._entry_numbers),
                "kind": kind,
                "amount": amount,
                "balance": self._balances[account],
                "day": self._day,
            }
        )

    def _available(self, account):
        """How much money can be taken out of the account now."""
        return min(self._funds(account), self._left_of_daily_limit(account))

    def _left_of_daily_limit(self, account):
        limit = self._daily_limits[account]
        if limit is None:
            return math.inf
        # The limit may have been set below what has already left today.
        return max(limit - self._left_today[account], 0)

    def _funds(self, account, ending=None):
        """The money of the account that is free to be used."""
        if account in self._frozen or account in self._closed:
            return 0
        if account == BANK:
            return math.inf
        return self._unheld(account, ending) - self._floor(account)

    def _left(self, account):
        return {"left": self._shown_available(account)}

    def _shown_available(self, account):
        """What is available as an answer gives it: null stands for no bound."""
        available = self._available(account)
        return None if available == math.inf else available

    def _freeze(self, command):
        self._frozen.add(self._in_use(command["account"]))
        return {}

    def _unfreeze(self, command):
        self._frozen.discard(self._in_use(command["account"]))
        return {}

    def _set_limit(self, command):
        limit = valid_amount(command["limit"], least=0)
        account = self._in_use(command["account"])
        # A frozen account may get a new limit: its balance stays as it is.
        if account != BANK and self._unheld(account) < -limit:
            raise Refused("insufficient")
        return _replace(self._limits, account, limit)

    def _set_daily_limit(self, command):
        limit = command["amount"]
        if limit is not None:
            valid_amount(limit, least=0)
        account = self._in_use_but_not_bank(command["account"])
        return _replace(self._daily_limits, account, limit)

    def _set_minimum(self, command):
        minimum = valid_amount(command["amount"], least=0)
        account = self._in_use_but_not_bank(command["account"])
        # Not _funds: a frozen account may get a new minimum, as it may a limit.
        # A minimum of 0 asks for nothing, also below zero.
        if minimum and self._unheld(account) < minimum:
            raise Refused("insufficient")
        return _replace(self._minimums, account, minimum)

    def _set_owner(self, command):
        owner = valid_owner(command["owner"])
        account = self._in_use(command["account"])
        return _replace(self._owners, account, owner)

    def _next_day(self, command):
        self._day += 1
        self._left_today.clear()
        return {"day": self._day, "failed": self._run_due_payments()}

    def _set_fee(self, command):
        kind = command["kind"]
        # A list or object as `kind` cannot be used as a dictionary key.
        if not isinstance(kind, str) or kind not in self._fee_rates:
            raise Refused("unknown_command")
        rate = valid_amount(command["rate"], least=0)
        return _replace(self._fee_rates, kind, rate)

    def _balance(self, command):
        account = self._existing(command["account"])
        return {"balance": self._balances[account]}

    def _report_available(self, command):
        account = self._existing(command["account"])
        return {"available": self._shown_available(account)}

    def _list_holds(self, command):
        first = first_wanted(command)
        account = self._existing(command["account"])
        holds = [
            {"hold": number, "amount": hold.amount}
            for number, hold in reversed(self._holds.items())
            if hold.account == account
        ]
        return {"holds": holds[:first]}

    def _accounts(self, command):
        names = self._listed_names()[: first_wanted(command)]
        accounts = [
            {"account": name, "balance": self._balances[name]} for name in names
        ]
        return {"accounts": accounts}

    def _listed_names(self):
        """The names of the accounts that appear in lists, in their order."""
        return sorted(self._balances.keys() - self._closed, key=list_order)

    def _total(self, command):
        return {"total": sum(self._balances.values())}

    def _summary(self, command):
        first = first_wanted(command)
        day = self._day_so_far(command["day"])
        accounts = [
            _day_summary(name, self._entries[name], day)
            for name in self._listed_names()[:first]
        ]
        return {"accounts": accounts}

    def _day_so_far(self, day):
        """A day that has begun: today or one before it."""
        # type(): as in _later_day.
        if type(day) is not int or not 1 <= day <= self._day:
            raise Refused("bad_day")
        return day

    def _history(self, command):
        first = first_wanted(command)
        account = self._existing(command["account"])
        return {"entries": self._entries[account][:first]}

    def _audit(self, command):
        accepted = self._accepted[: first_wanted(command)]
        return {"commands": [kept["do"] for kept in accepted]}
