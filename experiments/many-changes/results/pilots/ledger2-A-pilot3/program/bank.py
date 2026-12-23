from typing import Callable, NamedTuple

from days import Days
from errors import Refused
from history import History
from holds import Holds
from keys import move_key
from payments import Payment, Payments
from shares import split_by_weight

# The account that collects the fees; it always exists and always has enough.
BANK = "bank"
# A fee rate is in hundredths of a percent: this many of them are the whole.
WHOLE_RATE = 10_000


def name_order(name):
    """Sort key for names: `bank` comes first; among the others case does not
    count, except between equal names.
    """
    return name != BANK, name.casefold(), name


class Accepted(NamedTuple):
    """An accepted command that does not only read, as it can be run again."""

    name: str
    action: Callable
    arguments: tuple


class Bank:
    """The accounts and their balances in whole cents, kept in memory.

    Every command that takes money out of an account answers with `left`: what
    could still be taken out of it afterwards (balance plus any credit, or less
    any minimum, and less money set aside; fees and daily limits do not count). For `bank`
    it is None, as there is no end to what it can pay; so is `available`.

    Money on hold is set aside: it stays in the balance, but wherever it is
    decided whether an account has enough, it counts as already gone. That is
    what `_free_money` does. Starting or releasing a hold changes no balance,
    so a frozen account accepts both. An account with a hold cannot be closed.

    A balance may go as far below zero as the account's credit limit, which is
    0 until set; `bank` has no such bound. An account can also have a minimum
    that must stay in it, 0 until set and always so for `bank`. While it is above
    0, the credit limit does not count. `_floor` tells which of the two bounds
    the balance. As money on hold counts as gone, the balance of an account with
    a minimum is never 0, so it cannot be closed. Every `set_` command answers with
    `before`, the value that was valid until then; it does so by storing the
    value through `_set`.

    A daily limit bounds the money that leaves an account on one day, fees not
    counted; it is None, for no limit, until set, and always so for `bank`.
    `_change` counts what leaves, so this covers every command, and also what
    left before the limit was set. Money on hold leaves only when captured.

    A part of an amount is rounded to whole cents against the holder: down for
    what the holder gets, up for what the holder has to pay. The exception is
    `split`, whose shares add up to the amount: see `split_by_weight`.

    Balances change only through `_change`, which records each change in the
    history under the name of the command; where several balances change, the
    account the money leaves comes first. It makes all the changes of a command
    or none, and refuses to take money out of a frozen account; money can reach
    it as it can any other.

    Where money leaves an account other than `bank` through `withdraw`,
    `transfer` or `split`, that account also pays a fee to `bank`; for `split`
    it is one fee of a `transfer` on the whole amount. The fee is a change of
    its own, of the kind `fee`, after those of the command.

    `rename` moves everything that is stored under the name of an account to the
    new one, so that nothing is left of the old name. Whatever is added that is
    stored by account has to be moved there too. The commands noted for `undo`
    keep the names they were given, as they are run again in the same order.

    An account can have an owner, a person's name; it is None until set. What
    takes money out of such an account, sets its money aside or changes anything
    else about it is refused unless the owner gives the command: its action gets
    `by`, the name of who gives it (None if unnamed), and checks it with
    `_refuse_not_owner` or `_refuse_unpermitted`, directly after unknown and
    closed accounts. A new command of this sort has to do the same. Putting
    money in, reading, and commands about the whole bank need no owner, and
    neither does a planned payment on its day.

    A closed account keeps its name, balance (zero) and history, which
    `balance` and `history` still answer. Everything else refuses it: that is
    what `_refuse_unusable` does, and `_balance_of` with it. A command that
    names several accounts passes them all to it at once, so that an unknown
    one is found before a closed one. What is planned for a later time is
    dropped by `close`: the payments from or to the account.

    A planned payment is run by `next_day` through `_send` on its day. It is
    part of that command, so it is not noted by itself.

    The history is listed oldest first. Every other list of numbered things
    begins with the highest number. Every list of accounts is sorted by
    `name_order` and leaves out the closed ones: it is built from
    `_listed_accounts`.

    `undo` starts over and runs all accepted commands but the last once more.
    A refused `batch` takes back its first commands in the same way, by running
    all accepted commands once more; it is not yet one of them. So everything
    that commands change is set up in `_start_over`, and what a
    command does depends only on that and on its arguments.
    """

    def __init__(self):
        self._accepted = []
        self._start_over()

    def _start_over(self):
        """The state before the first command."""
        self._balances = {BANK: 0}
        self._limits = {BANK: 0}
        self._minimums = {BANK: 0}
        self._daily_limits = {BANK: None}
        self._owners = {BANK: None}
        self._days = Days()
        self._fee_rates = {"withdraw": 0, "transfer": 0}
        self._history = History()
        self._holds = Holds()
        self._payments = Payments()
        self._frozen = set()
        self._closed = set()

    def open(self, account):
        if account in self._balances:
            raise Refused("exists")
        self._balances[account] = 0
        self._limits[account] = 0
        self._minimums[account] = 0
        self._daily_limits[account] = None
        self._owners[account] = None
        return {}

    def rename(self, account, name, by):
        # Not a change of the balance, so a frozen account accepts it.
        self._refuse_reserved_or_unpermitted(account, by)
        if name in self._balances:
            raise Refused("exists")
        self._move_account(account, name)
        return {}

    def deposit(self, account, amount):
        self._change(("deposit", account, amount))
        return self.balance(account)

    def withdraw(self, account, amount, by):
        self._refuse_unpermitted(account, by)
        self._pay("withdraw", amount, (account, -amount))
        return {**self.balance(account), **self._left(account)}

    def transfer(self, source, target, amount, by):
        self._refuse_bad_receivers(source, target)
        self._refuse_not_owner(source, by)
        self._send(source, target, amount)
        return self._left(source)

    def split(self, source, targets, amount, weights, by):
        self._refuse_bad_receivers(source, *targets)
        self._refuse_not_owner(source, by)
        shares = split_by_weight(amount, weights)
        moves = ((source, -amount), *zip(targets, shares))
        self._pay("split", amount, *moves, fee_as="transfer")
        return {"shares": shares, **self._left(source)}

    def schedule(self, source, target, amount, day, by):
        if day <= self._days.today:
            raise Refused("bad_day")
        self._refuse_bad_receivers(source, target)
        self._refuse_not_owner(source, by)
        payment = Payment(source, target, amount, day)
        return {"payment": self._payments.add(payment)}

    def cancel_payment(self, payment, by):
        source = self._payments.find(payment).source  # Refuses unknown and ended.
        self._refuse_not_owner(source, by)
        self._payments.end(payment)
        return {}

    def payments(self):
        return {"payments": self._payments.listed()}

    def hold(self, account, amount, by):
        self._refuse_unpermitted(account, by)
        balance = self._balances[account]
        self._refuse_below_floor(account, balance - amount, self._floor_of(account))
        return {"hold": self._holds.add(account, amount)}

    def release(self, hold, by):
        account, _ = self._holds.find(hold)  # Refuses unknown and ended.
        self._refuse_not_owner(account, by)
        self._holds.end(hold)
        return {}

    def capture(self, hold, by):
        account, amount = self._holds.find(hold)
        self._refuse_not_owner(account, by)
        self._change(("capture", account, -amount), ending=hold)
        return self._left(account)

    def holds(self, account):
        self._refuse_unusable(account)
        return {"holds": self._holds.holds_of(account)}

    def available(self, account):
        self._refuse_unusable(account)
        return {"available": self._spendable(account)}

    def freeze(self, account, by):
        self._refuse_unpermitted(account, by)
        self._frozen.add(account)
        return {}

    def unfreeze(self, account, by):
        self._refuse_unpermitted(account, by)
        self._frozen.discard(account)
        return {}

    def close(self, account, by):
        # Not a change of the balance, so a frozen account accepts it.
        self._refuse_reserved_or_unpermitted(account, by)
        if self._balances[account] != 0 or self._holds.holds_of(account):
            raise Refused("not_empty")
        self._closed.add(account)
        self._payments.drop_of(account)
        return {}

    def set_limit(self, account, limit, by):
        # Not a change of the balance, so a frozen account accepts it.
        self._refuse_unpermitted(account, by)
        floor = self._floor(limit, self._minimums[account])
        self._refuse_below_floor(account, self._balances[account], floor)
        return self._set(self._limits, account, limit)

    def set_minimum(self, account, minimum, by):
        # Not a change of the balance, so a frozen account accepts it.
        self._refuse_reserved_or_unpermitted(account, by)
        floor = self._floor(self._limits[account], minimum)
        self._refuse_below_floor(account, self._balances[account], floor)
        return self._set(self._minimums, account, minimum)

    def set_daily_limit(self, account, limit, by):
        # Not a change of the balance, so a frozen account accepts it.
        self._refuse_reserved_or_unpermitted(account, by)
        return self._set(self._daily_limits, account, limit)

    def set_owner(self, account, owner, by):
        # Not a change of the balance, so a frozen account accepts it.
        self._refuse_unpermitted(account, by)
        return self._set(self._owners, account, owner)

    def next_day(self):
        self._days.start_next()
        failed = self._run_due_payments()
        return {"day": self._days.today, "failed": failed}

    def set_fee(self, kind, rate):
        return self._set(self._fee_rates, kind, rate)

    def interest(self, rate):
        shares = [
            (account, self._balances[account] * rate // WHOLE_RATE)
            for account in self._interest_earners()
        ]
        paid = sum(share for _, share in shares)
        self._change(
            ("interest", BANK, -paid),
            *(("interest", account, share) for account, share in shares),
        )
        return {"paid": paid}

    def balance(self, account):
        self._refuse_unknown(account)
        return {"balance": self._balances[account]}

    def accounts(self):
        return {
            "accounts": [
                {"account": account, **self.balance(account)}
                for account in self._listed_accounts()
            ]
        }

    def total(self):
        return {"total": sum(self._balances.values())}

    def history(self, account):
        self._refuse_unknown(account)
        return {"entries": self._history.entries_of(account)}

    def summary(self, day):
        if not 1 <= day <= self._days.today:
            raise Refused("bad_day")
        return {
            "accounts": [
                {"account": account, **self._history.summary_of(account, day)}
                for account in self._listed_accounts()
            ]
        }

    def note_accepted(self, name, action, arguments):
        """Remembers an accepted command for `audit` and `undo`."""
        self._accepted.append(Accepted(name, action, tuple(arguments)))

    def audit(self):
        return {"commands": [command.name for command in self._accepted]}

    def undo(self):
        if not self._accepted:
            raise Refused("nothing_to_undo")
        self._accepted.pop()
        self._replay()
        return {}

    def batch(self, steps):
        """Runs all steps or none; a step takes the bank and gives its answer."""
        results = []
        for position, step in enumerate(steps):
            try:
                results.append(step(self))
            except Refused as refusal:
                self._replay()
                raise Refused(refusal.code, at=position) from refusal
        return {"results": results}

    def _replay(self):
        """The state that the accepted commands lead to, built up anew."""
        self._start_over()
        for command in self._accepted:
            command.action(self, *command.arguments)

    def _move_account(self, old, new):
        """Stores under `new` all that is stored of the open account `old`."""
        by_account = (
            self._balances,
            self._limits,
            self._minimums,
            self._daily_limits,
            self._owners,
        )
        for values in by_account:
            move_key(values, old, new)
        if old in self._frozen:
            self._frozen.remove(old)
            self._frozen.add(new)
        for records in (self._days, self._history, self._holds, self._payments):
            records.rename(old, new)

    def _run_due_payments(self):
        """Runs the payments of today; returns those that were refused."""
        failed = []
        for number, payment in self._payments.take_due(self._days.today):
            try:
                # It was permitted when planned, so no owner is asked now.
                self._refuse_bad_receivers(payment.source, payment.target)
                self._send(payment.source, payment.target, payment.amount)
            except Refused as refusal:
                failed.append({"payment": number, "error": refusal.code})
        return failed

    def _send(self, source, target, amount):
        """Moves the money of a transfer, with its fee."""
        self._pay("transfer", amount, (source, -amount), (target, amount))

    def _listed_accounts(self):
        return sorted(self._balances.keys() - self._closed, key=name_order)

    def _interest_earners(self):
        """The accounts that interest is paid to, in the order of lists."""
        return [
            account
            for account in self._listed_accounts()
            if account != BANK and self._balances[account] > 0
        ]

    def _refuse_unknown(self, account):
        if account not in self._balances:
            raise Refused("unknown_account")

    def _refuse_bad_receivers(self, source, *targets):
        """Refuses accounts that money cannot be sent to from `source`."""
        accounts = (source, *targets)
        if len(set(accounts)) < len(accounts):
            raise Refused("same_account")
        self._refuse_unusable(*accounts)

    def _refuse_unusable(self, *accounts):
        """Refuses any unknown account first, then any closed one."""
        for account in accounts:
            self._refuse_unknown(account)
        if not self._closed.isdisjoint(accounts):
            raise Refused("closed")

    def _refuse_reserved_or_unpermitted(self, account, by):
        """For what `bank` never accepts, whoever gives the command."""
        if account == BANK:
            raise Refused("reserved")
        self._refuse_unpermitted(account, by)

    def _refuse_unpermitted(self, account, by):
        """Refuses an unusable account, then anyone but its owner."""
        self._refuse_unusable(account)
        self._refuse_not_owner(account, by)

    def _refuse_not_owner(self, account, by):
        owner = self._owners[account]
        if owner is not None and by != owner:
            raise Refused("not_allowed")

    def _balance_of(self, account):
        """The balance of an account that can still be used."""
        self._refuse_unusable(account)
        return self._balances[account]

    def _left(self, account):
        return {"left": self._spendable(account)}

    def _spendable(self, account):
        """What can still be taken out; None for `bank`, which has no end."""
        if account == BANK:
            return None
        floor = self._floor_of(account)
        return self._free_money(account, self._balances[account], floor)

    def _floor(self, limit, minimum):
        """The lowest balance that a credit limit and a minimum allow."""
        return minimum or -limit

    def _floor_of(self, account):
        return self._floor(self._limits[account], self._minimums[account])

    def _free_money(self, account, balance, floor, ending=None):
        """What is above the floor after the holds, except `ending`."""
        return balance - floor - self._holds.total_of(account, without=ending)

    def _set(self, values, key, value):
        before = values[key]
        values[key] = value
        return {"before": before}

    def _pay(self, kind, amount, *moves, fee_as=None):
        """Each move is (account, difference), the paying account first.

        `fee_as` names the command whose fee is due, if it is not `kind`.
        """
        payer = moves[0][0]
        self._change(
            *((kind, account, difference) for account, difference in moves),
            *self._fee_changes(fee_as or kind, payer, amount),
        )

    def _fee_changes(self, kind, payer, amount):
        if payer == BANK:
            return []
        # Rounded up to whole cents, as the holder has to pay it.
        fee = -(-amount * self._fee_rates[kind] // WHOLE_RATE)
        return [("fee", payer, -fee), ("fee", BANK, fee)]

    def _change(self, *changes, ending=None):
        """Each change is (kind, account, difference), made in this order.

        The hold `ending`, if given, ends together with these changes.
        """
        planned = []
        new_balances = {}
        for kind, account, difference in changes:
            balance = new_balances.get(account, self._balance_of(account))
            new_balances[account] = balance + difference
            planned.append((kind, account, difference, new_balances[account]))
        self._refuse_frozen(planned)
        outflows = self._outflows(planned)
        self._refuse_over_daily_limit(outflows)
        self._refuse_overdrawn(new_balances, ending)
        for kind, account, difference, new_balance in planned:
            self._balances[account] = new_balance
            self._history.record(
                self._days.today, account, kind, difference, new_balance
            )
        for account, amount in outflows:
            self._days.add_outflow(account, amount)
        if ending is not None:
            self._holds.end(ending)

    def _refuse_frozen(self, planned):
        # Only money leaving is refused; a difference of zero cents is none.
        if any(diff < 0 and account in self._frozen for _, account, diff, _ in planned):
            raise Refused("frozen")

    def _outflows(self, planned):
        """(account, amount) for all money leaving an account, except fees."""
        return [
            (account, -difference)
            for kind, account, difference, _ in planned
            if difference < 0 and kind != "fee"
        ]

    def _refuse_over_daily_limit(self, outflows):
        # A command takes money out of an account in one change at most.
        for account, amount in outflows:
            limit = self._daily_limits[account]
            if limit is not None and self._days.outflow_of(account) + amount > limit:
                raise Refused("over_daily_limit")

    def _refuse_overdrawn(self, new_balances, ending):
        for account, new_balance in new_balances.items():
            floor = self._floor_of(account)
            self._refuse_below_floor(account, new_balance, floor, ending)

    def _refuse_below_floor(self, account, balance, floor, ending=None):
        if account != BANK and self._free_money(account, balance, floor, ending) < 0:
            raise Refused("insufficient")
