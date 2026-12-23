"""The accounts and the commands on them. REQUIREMENTS.md says what they do.

A refused command raises Refused. When several errors apply, the first in the
order given in REQUIREMENTS.md wins, so each command makes its checks in that
order and changes nothing until all of them have passed. Only a batch, which
cannot know this beforehand, takes back what it has changed when refused.
"""

from collections import Counter
from copy import deepcopy

from history import FEE, History
from holds import Holds
from payments import Payments
from shares import shares_by_weight

MAX_NAME_LENGTH = 12
# The account that gets the fees. It exists from the start and never runs out.
BANK = "bank"
# The commands whose fee `set_fee` sets; `split` costs that of `transfer`.
FEE_KINDS = ("withdraw", "transfer")
# A rate is in hundredths of a percent: this many of them are the whole amount.
RATE_WHOLE = 10_000
# The commands a batch must not contain.
NOT_IN_BATCH = ("batch", "undo")


class Refused(Exception):
    """A command is refused with an error code and maybe more answer fields."""

    def __init__(self, error, **fields):
        super().__init__(error)
        self.answer = {"ok": False, "error": error, **fields}


def new_name(text):
    """Return a name given by a command, without the blanks around it."""
    name = text.strip()
    if not 1 <= len(name) <= MAX_NAME_LENGTH:
        raise Refused("bad_name")
    return name


def checked_amount(value, minimum=1):
    """Return value if it is an int (not a bool) of at least `minimum`."""
    if type(value) is not int or value < minimum:
        raise Refused("bad_amount")
    return value


def name_order(name):
    """The sort key of account names; every list of accounts is sorted by it."""
    # `bank` first (False sorts before True), the others without regard to
    # case; the name itself orders names that differ only so.
    return name != BANK, name.casefold(), name


def move_key(mapping, old, new):
    """Put what a dict has under `old`, if anything, under `new` instead."""
    if old in mapping:
        mapping[new] = mapping.pop(old)


def listing(read):
    """Let a command that only reads and answers a list take `first`.

    Every such command is wrapped in this. `first` is checked before the
    command runs, so `bad_amount` wins over the errors of the lookup.
    """

    def read_first_entries(command):
        # Without `first` the count stays None, and [:None] keeps everything.
        count = checked_amount(command["first"]) if "first" in command else None
        return {
            key: value[:count] if isinstance(value, list) else value
            for key, value in read(command).items()
        }

    return read_first_entries


class Bank:
    def __init__(self):
        self._start_over()

    def _start_over(self):
        """Set up the bank as it is before the first command.

        _replay calls this and then carries out earlier commands again. So
        everything a command can change is set here, and what a command does
        depends on nothing but this and the commands before it.
        """
        # Whatever is kept here by the name of an account, also in History,
        # Holds and Payments, has to move with it in _rename.
        self._balances = {BANK: 0}
        # How far below zero a balance may go; an account without one: 0.
        self._limits = {}
        # What must stay in an account; without one or 0: the limit counts.
        self._minimums = {}
        self._day = 1
        # How much may leave an account in one day; without one or None: any.
        self._daily_limits = {}
        self._history = History()
        self._holds = Holds()
        self._payments = Payments()
        self._frozen = set()
        # The owner of an account; without one or None: anybody may act on it.
        self._owners = {}
        # Closed accounts keep their balance (zero) and history, and their name.
        self._closed = set()
        self._fee_rates = dict.fromkeys(FEE_KINDS, 0)
        # The accepted commands that do more than read and are not undone.
        self._accepted = []
        # A new command goes into the table that fits it: audit and undo leave
        # out everything in _reads. One that takes money out of an account, sets
        # money aside or changes anything else about it must _check_allowed.
        self._reads = {
            "balance": self._balance,
            "history": listing(self._read_history),
            "audit": listing(self._read_audit),
            "accounts": listing(self._read_accounts),
            "total": self._total,
            "holds": listing(self._read_holds),
            "available": self._available,
            "payments": listing(self._read_payments),
            "summary": listing(self._read_summary),
        }
        self._changes = {
            "open": self._open,
            "rename": self._rename,
            "deposit": self._deposit,
            "withdraw": self._withdraw,
            "transfer": self._transfer,
            "split": self._split,
            "freeze": self._freeze,
            "unfreeze": self._unfreeze,
            "set_limit": self._set_limit,
            "set_minimum": self._set_minimum,
            "set_fee": self._set_fee,
            "close": self._close,
            "hold": self._hold,
            "release": self._release,
            "capture": self._capture,
            "batch": self._batch,
            "interest": self._interest,
            "next_day": self._next_day,
            "set_daily_limit": self._set_daily_limit,
            "set_owner": self._set_owner,
            "schedule": self._schedule,
            "cancel_payment": self._cancel_payment,
        }
        # `undo` is in neither table: audit never lists it, nor is it undone.
        self._commands = {**self._reads, **self._changes, "undo": self._undo}

    def answer(self, command):
        """Carry out one command (a dict) and return its answer (a dict)."""
        answer = self._carry_out(command)
        if answer["ok"] and command["do"] in self._changes:
            # A deep copy: a batch holds further commands.
            self._accepted.append(deepcopy(command))
        return answer

    def _carry_out(self, command):
        """Like answer, but without listing the command as accepted."""
        try:
            fields = self._action(command["do"])(command)
        except Refused as refusal:
            return refusal.answer
        return {"ok": True, **fields}

    def _replay(self, commands):
        """Put the bank in the state that these accepted commands lead to."""
        self._start_over()
        for command in commands:
            self.answer(command)

    def _action(self, do):
        # A "do" that is not text may be unhashable, so test the type first.
        if not isinstance(do, str) or do not in self._commands:
            raise Refused("unknown_command")
        return self._commands[do]

    def _existing(self, account):
        """Return the name of an account that is looked up, as it was sent.

        The account may be closed: only for `balance` and `history` is that
        right. Every other command uses _in_use or _check_not_closed.
        """
        if account not in self._balances:
            raise Refused("unknown_account")
        return account

    def _in_use(self, account):
        """Like _existing, for an account that must not be closed."""
        name = self._existing(account)
        self._check_not_closed(name)
        return name

    def _check_not_closed(self, *accounts):
        if not self._closed.isdisjoint(accounts):
            raise Refused("closed")

    def _check_allowed(self, account, command):
        """Refuse a command on an account with an owner that is not by them."""
        owner = self._owners.get(account)
        if owner is not None and command.get("by") != owner:
            raise Refused("not_allowed")

    def _in_use_by_owner(self, command):
        """Like _in_use, for a command that only the owner may give."""
        name = self._in_use(command["account"])
        self._check_allowed(name, command)
        return name

    def _not_bank_in_use_by_owner(self, command):
        """Like _in_use_by_owner, for a command that is refused for `bank`."""
        if self._existing(command["account"]) == BANK:
            raise Refused("reserved")
        return self._in_use_by_owner(command)

    def _open_accounts(self):
        """Return the accounts that are not closed, sorted for a list.

        Every list of accounts takes its accounts from here.
        """
        return sorted(self._balances.keys() - self._closed, key=name_order)

    def _open(self, command):
        name = new_name(command["account"])
        self._check_free(name)
        self._balances[name] = 0
        return {}

    def _check_free(self, name):
        """Refuse to give an account a name that an account has."""
        if name in self._balances:
            raise Refused("exists")

    def _rename(self, command):
        name = new_name(command["name"])
        # `unknown_account` comes before `exists`, `reserved` comes after it.
        self._existing(command["account"])
        self._check_free(name)
        old = self._not_bank_in_use_by_owner(command)
        self._move_account(old, name)
        return {}

    def _move_account(self, old, new):
        """Move all that belongs to an open account to a name that is free.

        The accepted commands keep the old name: undo carries them out again in
        their order, so each meets the names of its own time.
        """
        by_names = (
            self._balances,
            self._limits,
            self._minimums,
            self._daily_limits,
            self._owners,
        )
        for by_name in by_names:
            move_key(by_name, old, new)
        if old in self._frozen:
            self._frozen.remove(old)
            self._frozen.add(new)
        # A closed account cannot be renamed, so _closed never has `old`.
        self._history.rename(old, new)
        self._holds.rename(old, new)
        self._payments.rename(old, new)

    def _deposit(self, command):
        amount = checked_amount(command["amount"])
        account = self._in_use(command["account"])
        self._change_balances((command["do"], {account: amount}))
        return {"balance": self._balances[account]}

    def _withdraw(self, command):
        amount = checked_amount(command["amount"])
        account = self._in_use_by_owner(command)
        kind = command["do"]
        self._change_balances(
            (kind, {account: -amount}),
            self._fee_step(kind, account, amount),
        )
        return {"balance": self._balances[account], "left": self._left(account)}

    def _transfer(self, command):
        amount = checked_amount(command["amount"])
        source, [target] = self._parties(command, [command["to"]])
        # The source stands first, so its entry gets the lower number.
        kind = command["do"]
        self._change_balances(
            (kind, {source: -amount, target: amount}),
            self._fee_step(kind, source, amount),
        )
        return {"left": self._left(source)}

    def _split(self, command):
        amount = checked_amount(command["amount"])
        # Nothing can be divided over no accounts.
        if not command["to"]:
            raise Refused("bad_amount")
        weights = [checked_amount(part["weight"]) for part in command["to"]]
        receivers = [part["account"] for part in command["to"]]
        source, targets = self._parties(command, receivers)
        shares = shares_by_weight(amount, weights)
        self._change_balances(
            (command["do"], {source: -amount, **dict(zip(targets, shares))}),
            # The fee of one transfer of the whole amount.
            self._fee_step("transfer", source, amount),
        )
        return {"shares": shares, "left": self._left(source)}

    def _parties(self, command, receivers):
        """Return the account money is from and those it is to.

        All of them must differ. Only the owner of the one it is from may give
        the command.
        """
        source = self._existing(command["from"])
        targets = [self._existing(receiver) for receiver in receivers]
        if len({source, *targets}) <= len(targets):
            raise Refused("same_account")
        self._check_not_closed(source, *targets)
        self._check_allowed(source, command)
        return source, targets

    def _balance(self, command):
        account = self._existing(command["account"])
        return {"balance": self._balances[account]}

    def _read_history(self, command):
        account = self._existing(command["account"])
        return {"entries": self._history.entries_of(account)}

    def _read_audit(self, command):
        return {"commands": [accepted["do"] for accepted in self._accepted]}

    def _undo(self, command):
        if not self._accepted:
            raise Refused("nothing_to_undo")
        self._replay(self._accepted[:-1])
        return {}

    def _batch(self, command):
        commands = command["commands"]
        if any(inner["do"] in NOT_IN_BATCH for inner in commands):
            raise Refused("bad_command")
        results = []
        for at, inner in enumerate(commands):
            result = self._carry_out(inner)
            if not result["ok"]:
                # Takes back what the commands before this one have changed.
                self._replay(self._accepted)
                raise Refused(result["error"], at=at)
            results.append(result)
        return {"results": results}

    def _read_accounts(self, command):
        return {
            "accounts": [
                {"account": name, "balance": self._balances[name]}
                for name in self._open_accounts()
            ]
        }

    def _total(self, command):
        return {"total": sum(self._balances.values())}

    def _freeze(self, command):
        self._frozen.add(self._in_use_by_owner(command))
        return {}

    def _unfreeze(self, command):
        self._frozen.discard(self._in_use_by_owner(command))
        return {}

    def _close(self, command):
        account = self._not_bank_in_use_by_owner(command)
        holds = self._holds.total_of(account)
        if self._balances[account] != 0 or holds or self._minimum(account):
            raise Refused("not_empty")
        # REQUIREMENTS.md, 9: whatever is planned for later with this account,
        # on either side, ends here without happening.
        self._payments.end_all_of(account)
        self._closed.add(account)
        return {}

    def _set_limit(self, command):
        limit = checked_amount(command["limit"], minimum=0)
        account = self._in_use_by_owner(command)
        if account != BANK and self._unheld(account) < -limit:
            raise Refused("insufficient")
        before = self._limit(account)
        self._limits[account] = limit
        return {"before": before}

    def _set_minimum(self, command):
        minimum = checked_amount(command["amount"], minimum=0)
        account = self._not_bank_in_use_by_owner(command)
        # No minimum, 0, asks for no money: the credit limit counts again.
        if minimum and self._unheld(account) < minimum:
            raise Refused("insufficient")
        before = self._minimum(account)
        self._minimums[account] = minimum
        return {"before": before}

    def _next_day(self, command):
        self._day += 1
        return {"day": self._day, "failed": self._run_due_payments()}

    def _run_due_payments(self):
        """Run the payments of today and return those that are refused."""
        failed = []
        for payment in self._payments.take_due(self._day):
            # Not through answer: audit and undo know only the `next_day`.
            result = self._carry_out(
                {
                    "do": "transfer",
                    "from": payment.source,
                    "to": payment.target,
                    "amount": payment.amount,
                    # A due payment needs no permission: give it as the owner.
                    "by": self._owners.get(payment.source),
                }
            )
            if not result["ok"]:
                failed.append({"payment": payment.number, "error": result["error"]})
        return failed

    def _schedule(self, command):
        amount = checked_amount(command["amount"])
        day = self._future_day(command["day"])
        source, [target] = self._parties(command, [command["to"]])
        return {"payment": self._payments.add(source, target, amount, day)}

    def _future_day(self, value):
        """Return value if it is the number of a day later than today."""
        if type(value) is not int or value <= self._day:
            raise Refused("bad_day")
        return value

    def _cancel_payment(self, command):
        payment = self._payments.find(command["payment"])
        if payment is None:
            raise Refused("unknown_payment")
        self._check_allowed(payment.source, command)
        self._payments.end(payment.number)
        return {}

    def _read_payments(self, command):
        return {
            "payments": [
                {
                    "payment": payment.number,
                    "from": payment.source,
                    "to": payment.target,
                    "amount": payment.amount,
                    "day": payment.day,
                }
                for payment in self._payments.to_come()
            ]
        }

    def _read_summary(self, command):
        day = self._day_so_far(command["day"])
        return {
            "accounts": [
                {"account": name, **self._history.day_summary(name, day)}
                for name in self._open_accounts()
            ]
        }

    def _day_so_far(self, value):
        """Return value if it is the number of today or an earlier day."""
        if type(value) is not int or not 1 <= value <= self._day:
            raise Refused("bad_day")
        return value

    def _set_daily_limit(self, command):
        limit = command["amount"]
        if limit is not None:
            checked_amount(limit, minimum=0)
        account = self._not_bank_in_use_by_owner(command)
        before = self._daily_limits.get(account)
        self._daily_limits[account] = limit
        return {"before": before}

    def _set_owner(self, command):
        owner = command["owner"]
        if owner is not None:
            owner = new_name(owner)
        account = self._in_use_by_owner(command)
        before = self._owners.get(account)
        self._owners[account] = owner
        return {"before": before}

    def _hold(self, command):
        amount = checked_amount(command["amount"])
        account = self._in_use_by_owner(command)
        # No money leaves, so a frozen account can have a new hold.
        self._check_enough(account, amount)
        return {"hold": self._holds.add(account, amount)}

    def _release(self, command):
        self._holds.end(self._running_hold(command).number)
        return {}

    def _capture(self, command):
        hold = self._running_hold(command)
        self._change_balances((command["do"], {hold.account: -hold.amount}), ends=hold)
        return {"left": self._left(hold.account)}

    def _running_hold(self, command):
        """Return the hold a command names, if its giver may act on it.

        Its account is not closed: an account with a hold cannot be closed.
        """
        hold = self._holds.find(command["hold"])
        if hold is None:
            raise Refused("unknown_hold")
        self._check_allowed(hold.account, command)
        return hold

    def _read_holds(self, command):
        account = self._in_use(command["account"])
        return {
            "holds": [
                {"hold": hold.number, "amount": hold.amount}
                for hold in self._holds.of_account(account)
            ]
        }

    def _available(self, command):
        account = self._in_use(command["account"])
        return {"available": self._left(account)}

    def _set_fee(self, command):
        kind = command["kind"]
        # REQUIREMENTS.md, 7: any other kind names no command with a fee.
        if kind not in FEE_KINDS:
            raise Refused("unknown_command")
        rate = checked_amount(command["rate"], minimum=0)
        before = self._fee_rates[kind]
        self._fee_rates[kind] = rate
        return {"before": before}

    def _interest(self, command):
        rate = checked_amount(command["rate"])
        shares = self._interest_shares(rate)
        paid = sum(shares.values())
        # `bank` stands first, so its entry gets the lowest number.
        self._change_balances((command["do"], {BANK: -paid, **shares}))
        # The money leaves `bank`, so `left` is that of `bank`.
        return {"paid": paid, "left": self._left(BANK)}

    def _interest_shares(self, rate):
        """Return the interest of each account that gets any, in list order."""
        # Rounded down, against the holder. Closed accounts are not listed.
        return {
            name: self._balances[name] * rate // RATE_WHOLE
            for name in self._open_accounts()
            if name != BANK and self._balances[name] > 0
        }

    def _fee_step(self, kind, payer, amount):
        """Return the balance changes for the fee on an amount `payer` pays."""
        if payer == BANK:
            return FEE, {}
        # Rounded up, against the payer. Integers only, so it stays exact.
        fee = -(-amount * self._fee_rates[kind] // RATE_WHOLE)
        return FEE, {payer: -fee, BANK: fee}

    def _limit(self, account):
        return self._limits.get(account, 0)

    def _minimum(self, account):
        return self._minimums.get(account, 0)

    def _lowest_balance(self, account):
        """Return how low money taken out may bring a balance, holds aside."""
        # A minimum above 0 takes the place of the credit limit.
        return self._minimum(account) or -self._limit(account)

    def _unheld(self, account):
        """Return the balance with the holds counted as already gone."""
        return self._balances[account] - self._holds.total_of(account)

    def _left(self, account):
        """Return how much can still be taken out; None means without end."""
        if account == BANK:
            return None
        return self._unheld(account) - self._lowest_balance(account)

    def _check_enough(self, account, amount):
        """Refuse if less than `amount` is left in the account."""
        left = self._left(account)
        if left is not None and amount > left:
            raise Refused("insufficient")

    def _change_balances(self, *steps, ends=None):
        """Make all the balance changes of one command, or none of them.

        Each step is a history kind and a dict that maps accounts to the amount
        added to them (negative when money leaves). Steps and accounts stand in
        the order of their history entries. No balance is changed anywhere
        else, so no command gets around these checks.

        `ends` is a hold that ends with these changes: its money is free for
        them, and it stays if they are refused.
        """
        changes = [
            (account, kind, change)
            for kind, step in steps
            for account, change in step.items()
        ]
        self._check_not_frozen(changes)
        self._check_daily_limits(changes)
        self._check_covered(changes, ends)
        if ends:
            self._holds.end(ends.number)
        for account, kind, change in changes:
            self._balances[account] += change
            balance = self._balances[account]
            self._history.record(self._day, account, kind, change, balance)

    def _check_not_frozen(self, changes):
        """Refuse to take money out of a frozen account; it may receive some."""
        if any(change < 0 and name in self._frozen for name, _, change in changes):
            raise Refused("frozen")

    def _check_daily_limits(self, changes):
        """Refuse to let more leave an account today than its limit allows."""
        leaving = Counter()
        for account, kind, change in changes:
            if kind != FEE and change < 0:
                leaving[account] -= change
        for account, amount in leaving.items():
            limit = self._daily_limits.get(account)
            if limit is None:
                continue
            if self._history.paid_out(account, self._day) + amount > limit:
                raise Refused("over_daily_limit")

    def _check_covered(self, changes, ends):
        """Refuse to take more out of an account than is left in it."""
        # The money of a hold that ends counts like money coming in.
        totals = Counter({ends.account: ends.amount} if ends else {})
        for account, _, change in changes:
            totals[account] += change
        for account, total in totals.items():
            self._check_enough(account, -total)
