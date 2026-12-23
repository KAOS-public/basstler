"""Accounts with money in whole cents, and the commands that work on them."""

import collections
import copy
import itertools

# The account that receives the fees; it exists from the start.
BANK = "bank"

# The kind of the entries of a fee; daily limits do not count these.
FEE = "fee"

# The rate of interest counts in hundredths of a percent: parts of this.
RATE_SCALE = 10_000

# What a command does to the state. Only those that change it are listed by
# audit and can be undone.
READS, CHANGES, UNDOES = "reads", "changes", "undoes"

# A batch that holds one of these is refused as a whole.
NOT_IN_BATCH = ("batch", "undo")


class Refused(Exception):
    """A command is refused; the message is the error code.

    at is the position of the refused command in its batch, if it is in one.
    """

    def __init__(self, code, at=None):
        super().__init__(code)
        self.fields = {"error": code}
        if at is not None:
            self.fields["at"] = at


def checked_whole_number(value, minimum):
    # type() rather than isinstance(): true is a bool, which is a kind of int.
    if type(value) is not int or value < minimum:
        raise Refused("bad_amount")
    return value


def checked_amount(command):
    return checked_whole_number(command["amount"], 1)


def checked_number(number, live, code):
    """The number of a thing that still exists, such as a hold."""
    # type() first: true and 1.0 would find number 1, a list cannot be a key.
    if type(number) is not int or number not in live:
        raise Refused(code)
    return number


def interest_on(balance, rate):
    """In whole cents; exactly half a cent goes to the even cent."""
    # Whole numbers only: a float would lose cents of large balances.
    cents, rest = divmod(balance * rate, RATE_SCALE)
    round_up = 2 * rest > RATE_SCALE or (2 * rest == RATE_SCALE and cents % 2)
    return cents + 1 if round_up else cents


def is_below_limit(account, balance, limit):
    # The bank always has enough money, whatever limit it was given.
    return account != BANK and balance < -limit


def money_leaving(changes):
    """What each account pays out by these changes, fees not counted."""
    leaving = collections.Counter()
    for account, amount, kind in changes:
        if amount < 0 and kind != FEE:
            leaving[account] -= amount
    return leaving


def name_order(account):
    """Sort key: without regard to case, then by plain text."""
    return account.casefold(), account


class Bank:
    """Each command checks in the order of the errors, then changes state."""

    def __init__(self):
        self._start_over()
        # name: (method, what the command does to the state)
        self._commands = {
            "open": (self._open, CHANGES),
            "deposit": (self._deposit, CHANGES),
            "withdraw": (self._withdraw, CHANGES),
            "balance": (self._balance, READS),
            "transfer": (self._transfer, CHANGES),
            "history": (self._history, READS),
            "freeze": (self._freeze, CHANGES),
            "unfreeze": (self._unfreeze, CHANGES),
            "set_limit": (self._set_limit, CHANGES),
            "audit": (self._audit, READS),
            "set_fee": (self._set_fee, CHANGES),
            "accounts": (self._accounts, READS),
            "total": (self._total, READS),
            "close": (self._close, CHANGES),
            "hold": (self._hold, CHANGES),
            "release": (self._release, CHANGES),
            "capture": (self._capture, CHANGES),
            "available": (self._available, READS),
            "undo": (self._undo, UNDOES),
            "batch": (self._batch, CHANGES),
            "interest": (self._interest, CHANGES),
            "next_day": (self._next_day, CHANGES),
            "set_daily_limit": (self._set_daily_limit, CHANGES),
            "schedule": (self._schedule, CHANGES),
            "cancel_payment": (self._cancel_payment, CHANGES),
            "payments": (self._list_payments, READS),
        }

    def _start_over(self):
        """Set the state of a run in which no command has been given."""
        self._balances = {}
        self._limits = {}
        self._entries = {}
        self._frozen = set()
        self._closed = set()
        # number: (account, amount) of every hold that has not ended
        self._holds = {}
        self._hold_numbers = itertools.count(1)
        self._entry_numbers = itertools.count(1)
        # every accepted command that changes the state, oldest first
        self._accepted_changes = []
        self._fees = {"withdraw": 0, "transfer": 0}
        self._day = 1
        # accounts without a daily limit are not in it
        self._daily_limits = {}
        # what has left each account today, fees not counted
        self._left_today = collections.Counter()
        # number: from, to, amount and day of every payment still to come;
        # in the order of the numbers
        self._payments = {}
        self._payment_numbers = itertools.count(1)
        self._add_account(BANK)

    def execute(self, command):
        """Carry out one command and return its answer."""
        try:
            effect, answer = self._carry_out(command)
        except Refused as refusal:
            return {"ok": False, **refusal.fields}
        if effect == CHANGES:
            # A copy: undo replays it, whatever the caller does with theirs.
            self._accepted_changes.append(copy.deepcopy(command))
        return answer

    def _carry_out(self, command):
        """Run a command without listing it: its effect and its answer."""
        method, effect = self._look_up(command["do"])
        return effect, {"ok": True, **method(command)}

    def _look_up(self, name):
        # A list or object as name cannot be looked up in a dict.
        if not isinstance(name, str) or name not in self._commands:
            raise Refused("unknown_command")
        return self._commands[name]

    def _existing_balance(self, account):
        if account not in self._balances:
            raise Refused("unknown_account")
        return self._balances[account]

    def _check_not_closed(self, *accounts):
        if not self._closed.isdisjoint(accounts):
            raise Refused("closed")

    def _usable_balance(self, account):
        """The balance of an account that exists and is not closed."""
        balance = self._existing_balance(account)
        self._check_not_closed(account)
        return balance

    def _open(self, command):
        account = command["account"]
        if account in self._balances:
            raise Refused("exists")
        self._add_account(account)
        return {}

    def _add_account(self, account):
        self._balances[account] = 0
        self._limits[account] = 0
        self._entries[account] = []

    def _deposit(self, command):
        amount = checked_amount(command)
        account = command["account"]
        self._usable_balance(account)
        self._change_balances([(account, amount, command["do"])])
        return self._balance(command)

    def _withdraw(self, command):
        amount = checked_amount(command)
        account = command["account"]
        self._usable_balance(account)
        self._change_balances([
            (account, -amount, command["do"]),
            *self._fee_changes(command["do"], account),
        ])
        return self._balance(command)

    def _balance(self, command):
        return {"balance": self._existing_balance(command["account"])}

    def _transfer(self, command):
        amount = checked_amount(command)
        source, target = command["from"], command["to"]
        self._check_transfer_accounts(source, target)
        self._change_balances([
            (source, -amount, command["do"]),
            (target, amount, command["do"]),
            *self._fee_changes(command["do"], source),
        ])
        return {}

    def _check_transfer_accounts(self, source, target):
        """Check that money may be sent from the one to the other at all."""
        self._existing_balance(source)
        self._existing_balance(target)
        if source == target:
            raise Refused("same_account")
        self._check_not_closed(source, target)

    def _history(self, command):
        account = command["account"]
        self._existing_balance(account)
        return {"entries": [dict(entry) for entry in self._entries[account]]}

    def _freeze(self, command):
        account = command["account"]
        self._usable_balance(account)
        self._frozen.add(account)
        return {}

    def _unfreeze(self, command):
        account = command["account"]
        self._usable_balance(account)
        self._frozen.discard(account)
        return {}

    def _set_limit(self, command):
        limit = checked_whole_number(command["limit"], 0)
        account = command["account"]
        self._usable_balance(account)
        if self._is_short(account, limit):
            raise Refused("insufficient")
        self._limits[account] = limit
        return {}

    def _audit(self, command):
        return {"commands": [done["do"] for done in self._accepted_changes]}

    def _undo(self, command):
        """Take back the last change by repeating all those before it.

        This restores every part of the state, numbers included, for every
        command, as long as a command's effect depends only on the command
        and the state.
        """
        if not self._accepted_changes:
            raise Refused("nothing_to_undo")
        self._rebuild(self._accepted_changes[:-1])
        return {}

    def _rebuild(self, changes):
        """Set the state that these accepted commands lead to."""
        self._start_over()
        for done in changes:
            self.execute(done)

    def _batch(self, command):
        """Carry out all commands of the batch, or none of them."""
        commands = command["commands"]
        if any(inner["do"] in NOT_IN_BATCH for inner in commands):
            raise Refused("bad_command")
        results = []
        for position, inner in enumerate(commands):
            try:
                results.append(self._carry_out(inner)[1])
            except Refused as refusal:
                # The batch is not listed yet: this drops what it has done.
                self._rebuild(self._accepted_changes)
                raise Refused(str(refusal), at=position) from refusal
        return {"results": results}

    def _next_day(self, command):
        self._day += 1
        self._left_today.clear()
        return {"day": self._day, "failed": self._run_due_payments()}

    def _run_due_payments(self):
        """Transfer what is planned for today; answer what was refused."""
        due = [number for number, payment in self._payments.items()
               if payment["day"] == self._day]
        failed = []
        for number in due:
            payment = self._payments.pop(number)
            try:
                # Not listed by audit: it is part of next_day.
                self._carry_out({"do": "transfer", **payment})
            except Refused as refusal:
                failed.append({"payment": number, "error": str(refusal)})
        return failed

    def _schedule(self, command):
        amount = checked_amount(command)
        day = self._checked_later_day(command["day"])
        source, target = command["from"], command["to"]
        self._check_transfer_accounts(source, target)
        number = next(self._payment_numbers)
        self._payments[number] = {
            "from": source, "to": target, "amount": amount, "day": day}
        return {"payment": number}

    def _checked_later_day(self, day):
        # type() rather than isinstance(), as for whole numbers.
        if type(day) is not int or day <= self._day:
            raise Refused("bad_day")
        return day

    def _cancel_payment(self, command):
        del self._payments[checked_number(
            command["payment"], self._payments, "unknown_payment")]
        return {}

    def _list_payments(self, command):
        # The sort keeps the order of the numbers within a day.
        ordered = sorted(self._payments.items(),
                         key=lambda numbered: numbered[1]["day"])
        return {"payments": [{"payment": number, **payment}
                             for number, payment in ordered]}

    def _set_daily_limit(self, command):
        limit = command["amount"]
        if limit is not None:
            checked_whole_number(limit, 0)
        account = command["account"]
        self._existing_balance(account)
        if account == BANK:
            raise Refused("reserved")
        self._check_not_closed(account)
        if limit is None:
            self._daily_limits.pop(account, None)
        else:
            self._daily_limits[account] = limit
        return {}

    def _set_fee(self, command):
        amount = checked_whole_number(command["amount"], 0)
        self._fees[command["kind"]] = amount
        return {}

    def _interest(self, command):
        """Pay interest out of the bank to all who can receive it."""
        rate = checked_whole_number(command["rate"], 1)
        shares = [(account, interest_on(balance, rate), command["do"])
                  for account, balance in self._interest_balances()]
        paid = sum(amount for _, amount, _ in shares)
        self._change_balances([(BANK, -paid, command["do"]), *shares])
        return {"paid": paid}

    def _interest_balances(self):
        """Who gets interest, and on what balance, in the order of lists."""
        return [(item["account"], item["balance"])
                for item in self._account_list(self._balances)
                if item["account"] != BANK
                and item["account"] not in self._frozen
                and item["balance"] > 0]

    def _close(self, command):
        account = command["account"]
        balance = self._existing_balance(account)
        if account == BANK:
            raise Refused("reserved")
        self._check_not_closed(account)
        if balance != 0 or self._held(account):
            raise Refused("not_empty")
        self._closed.add(account)
        return {}

    def _hold(self, command):
        amount = checked_amount(command)
        account = command["account"]
        self._usable_balance(account)
        if self._is_short(account, self._limits[account], change=-amount):
            raise Refused("insufficient")
        number = next(self._hold_numbers)
        self._holds[number] = (account, amount)
        return {"hold": number}

    def _release(self, command):
        del self._holds[self._live_hold(command)]
        return {}

    def _capture(self, command):
        number = self._live_hold(command)
        account, amount = self._holds[number]
        self._change_balances([(account, -amount, command["do"])],
                              ending_hold=number)
        return {}

    def _live_hold(self, command):
        return checked_number(command["hold"], self._holds, "unknown_hold")

    def _held(self, account, ending_hold=None):
        """The money on hold, without that of a hold which is about to end."""
        return sum(amount
                   for number, (holder, amount) in self._holds.items()
                   if holder == account and number != ending_hold)

    def _available(self, command):
        account = command["account"]
        balance = self._usable_balance(account)
        return {"available":
                balance + self._limits[account] - self._held(account)}

    def _is_short(self, account, limit, change=0, ending_hold=None):
        """Would the account lack money after this change, under this limit?

        Every command decides this here: money on hold counts as gone.
        """
        free = (self._balances[account] + change
                - self._held(account, ending_hold))
        return is_below_limit(account, free, limit)

    def _accounts(self, command):
        return {"accounts": self._account_list(self._balances)}

    def _total(self, command):
        return {"total": sum(self._balances.values())}

    def _account_list(self, accounts):
        """The list of these accounts as every answer shows it.

        Every list of accounts in an answer is built here: it leaves out
        closed accounts and is sorted.
        """
        listed = set(accounts) - self._closed
        return [{"account": account, "balance": self._balances[account]}
                for account in sorted(listed, key=name_order)]

    def _fee_changes(self, command_name, payer):
        """The changes that charge the fee of a command to the payer."""
        if payer == BANK:
            return []
        fee = self._fees[command_name]
        return [(payer, -fee, FEE), (BANK, fee, FEE)]

    def _change_balances(self, changes, ending_hold=None):
        """Change balances, all or none, and record every change.

        Every command changes balances through here only. changes holds
        (account, amount, kind) triples of existing accounts, in the order
        of their entries. An account may occur more than once; its limit
        applies to the sum of its amounts. ending_hold is the number of a
        hold that these changes use up; it ends if they are accepted.
        """
        self._check_not_frozen(changes)
        leaving = money_leaving(changes)
        self._check_daily_limits(leaving)
        self._check_covered(changes, ending_hold)
        self._holds.pop(ending_hold, None)
        self._left_today.update(leaving)
        for account, amount, kind in changes:
            self._balances[account] += amount
            self._record(kind, account, amount)

    def _check_not_frozen(self, changes):
        if any(amount and account in self._frozen
               for account, amount, _ in changes):
            raise Refused("frozen")

    def _check_daily_limits(self, leaving):
        for account, amount in leaving.items():
            limit = self._daily_limits.get(account)
            if limit is not None and self._left_today[account] + amount > limit:
                raise Refused("over_daily_limit")

    def _check_covered(self, changes, ending_hold):
        totals = collections.Counter()
        for account, amount, _ in changes:
            totals[account] += amount
        if any(self._is_short(account, self._limits[account], total,
                              ending_hold)
               for account, total in totals.items()):
            raise Refused("insufficient")

    def _record(self, kind, account, amount):
        if amount == 0:
            return
        self._entries[account].append({
            "number": next(self._entry_numbers),
            "kind": kind,
            "amount": amount,
            "balance": self._balances[account],
            "day": self._day,
        })
