"""The accounts and the commands on them.

A command makes its checks in the order in which their errors take precedence,
and changes nothing before the last check has passed; only `batch` can be refused after changes, which
`UndoableBank` then takes back. Balances are changed only
through `_change`, which records each change in the history of the account; `summary` counts from these entries,
taking money that leaves in an entry of kind `fee` as a fee paid. A
command that takes money out first passes the accounts it takes from to `_refuse_frozen`; money may reach a frozen account.
A closed account is only read: every other command that names an account looks it
up with `_usable`, or passes all the accounts it names to `_refuse_closed`.
Whether an account has enough money is decided with `_refuse_short` or `_available`,
which count money on hold as already gone
and, while an account has a minimum above 0, that minimum too instead of adding its credit limit.
A command that takes money out also passes the amount without fees to `_refuse_over_daily_limit`;
`_change` counts what has left each account today.
Money that leaves an account by a command with a fee goes through `_pay_out`.
A command that takes money out of an account, sets its money aside or changes anything else about it passes the account
to `_refuse_foreign` right after the check that it is not closed, or looks it up with `_changeable`.
`rename` moves all that is kept under a name with `_move_account`: what is newly kept by account belongs there.
What is planned for a later day is run by `next_day`, and `close` ends what is planned with the account.
"""

from checks import Refused, accepted, asked_first, checked_amount, checked_day, checked_past_day, given_by, given_name
from daybook import day_totals
from holds import Holds
from payments import Payments
from shares import divided

# Commands that change nothing; `audit` leaves them out and `undo` passes them over. A new command that only reads belongs here.
ONLY_READING = frozenset({"balance", "history", "audit", "accounts", "total", "holds", "available", "payments", "summary"})

# Commands that cannot be given inside a `batch`.
NOT_IN_BATCH = ("batch", "undo")

# Commands that are charged the fee of another command; every other one with a fee has a rate of its own.
FEE_OF = {"split": "transfer"}

# The account that always exists, receives the fees and can never run out of money.
BANK = "bank"


def part_of(amount, rate):
    """`rate` hundredths of a percent of an amount that the holder pays: rounded up to whole cents."""
    return -(-amount * rate // 10_000)


def share_of(amount, rate):
    """`rate` hundredths of a percent of an amount that the holder gets: rounded down to whole cents."""
    return amount * rate // 10_000


def account_order(name):
    """The sort key of every list of accounts: `bank` first, then by name without regard to case, then by plain text."""
    return name != BANK, name.casefold(), name


class Bank:
    def __init__(self):
        self.balances = {}
        self.histories = {}
        self.limits = {}  # how far below zero each balance may go
        self.minimums = {}  # how much must stay in each account; above 0 it puts the credit limit out of force
        self.frozen = set()
        self.holds = Holds()
        self.payments = Payments()
        self.closed = set()  # closed accounts keep their name, balance of 0 and history
        self.fee_rates = {"withdraw": 0, "transfer": 0}  # in hundredths of a percent
        self.audited = []  # names of the accepted commands that do not only read, oldest first
        self.entries_recorded = 0
        self.day = 1
        self.daily_limits = {}  # how much may leave an account in one day; None or missing: no limit
        self.left_today = {}  # how much has left each account today, fees not counted
        self.owners = {}  # who alone may take out or change an account; None or missing: anyone
        self.by = None  # who gives the command being executed
        self.running = None  # name of the command being executed: the `kind` of its entries
        self.commands = {
            "open": self.open,
            "rename": self.rename,
            "deposit": self.deposit,
            "withdraw": self.withdraw,
            "balance": self.balance,
            "transfer": self.transfer,
            "split": self.split,
            "history": self.history,
            "freeze": self.freeze,
            "unfreeze": self.unfreeze,
            "set_limit": self.set_limit,
            "set_minimum": self.set_minimum,
            "set_fee": self.set_fee,
            "audit": self.audit,
            "accounts": self.accounts,
            "total": self.total,
            "close": self.close,
            "hold": self.hold,
            "release": self.release,
            "capture": self.capture,
            "holds": self.list_holds,
            "available": self.available,
            "batch": self.batch,
            "interest": self.interest,
            "next_day": self.next_day,
            "set_daily_limit": self.set_daily_limit,
            "set_owner": self.set_owner,
            "schedule": self.schedule,
            "cancel_payment": self.cancel_payment,
            "payments": self.list_payments,
            "summary": self.summary,
        }
        self._add_account(BANK)

    def execute(self, command):
        """The fields that an accepted command answers with."""
        answer = self._run(command)
        if command["do"] not in ONLY_READING:
            self.audited.append(command["do"])
        return answer

    def batch(self, command):
        """Runs the commands in order. A refusal leaves the changes of those before it, for the caller to take back."""
        return {"results": [self._run_at(at, each) for at, each in enumerate(command["commands"])]}

    def _run_at(self, at, command):
        """The answer to the command at this position of a batch."""
        try:
            return accepted(self._run(command))
        except Refused as refusal:
            raise Refused(refusal.code, at=at) from refusal

    def _run(self, command):
        """Executes a command without listing it for `audit`."""
        do = command.get("do")
        if not isinstance(do, str) or do not in self.commands:
            raise Refused("unknown_command")
        if do == "batch":
            self._refuse_bad_batch(command)  # comes before a bad name in `by`
        self.by = given_by(command)
        self.running = do
        return self.commands[do](command)

    def open(self, command):
        name = given_name(command["account"])
        if name in self.balances:
            raise Refused("exists")
        self._add_account(name)
        return {}

    def rename(self, command):
        name = given_name(command["name"])
        account = self._existing(command["account"])
        if name in self.balances:
            raise Refused("exists")
        self._refuse_bank(account)
        self._refuse_closed(account)
        self._refuse_foreign(account)
        self._move_account(account, name)
        return {}

    def deposit(self, command):
        amount = checked_amount(command["amount"])
        account = self._usable(command["account"])
        self._change(account, amount)
        return self._balance_of(account)

    def withdraw(self, command):
        amount = checked_amount(command["amount"])
        account = self._existing(command["account"])
        self._pay_out(amount, account)
        return {**self._balance_of(account), **self._left_in(account)}

    def transfer(self, command):
        amount = checked_amount(command["amount"])
        source, target = self._both_ends(command)
        self._pay_out(amount, source, [(target, amount)])
        return self._left_in(source)

    def split(self, command):
        amount = checked_amount(command["amount"])
        weights = [checked_amount(each["weight"]) for each in command["to"]]
        if not weights:
            raise Refused("bad_amount")
        source = self._existing(command["from"])
        targets = [self._existing(each["account"]) for each in command["to"]]
        self._refuse_same(source, *targets)
        shares = divided(amount, weights)
        self._pay_out(amount, source, list(zip(targets, shares)))
        return {"shares": shares, **self._left_in(source)}

    def balance(self, command):
        return self._balance_of(self._existing(command["account"]))

    def history(self, command):
        count = asked_first(command)
        account = self._existing(command["account"])
        return {"entries": self.histories[account][:count]}

    def audit(self, command):
        return {"commands": self.audited[:asked_first(command)]}

    def accounts(self, command):
        names = self._listed_accounts(asked_first(command))
        return {"accounts": [{"account": name, **self._balance_of(name)} for name in names]}

    def summary(self, command):
        count = asked_first(command)
        day = checked_past_day(command["day"], self.day)
        names = self._listed_accounts(count)
        return {"accounts": [{"account": name, **day_totals(self.histories[name], day)} for name in names]}

    def total(self, command):
        return {"total": sum(self.balances.values())}

    def freeze(self, command):
        self.frozen.add(self._changeable(command))
        return {}

    def unfreeze(self, command):
        self.frozen.discard(self._changeable(command))
        return {}

    def set_limit(self, command):
        limit = checked_amount(command["limit"], least=0)
        account = self._changeable(command)
        if account != BANK and self.balances[account] - self.holds.total(account) < -limit:
            raise Refused("insufficient")
        before, self.limits[account] = self.limits[account], limit
        return {"before": before}

    def set_minimum(self, command):
        minimum = checked_amount(command["amount"], least=0)
        account = self._changeable_customer(command)
        # Not `_refuse_short`: the credit limit and the minimum until now do not matter, and 0 can always be set.
        if minimum and minimum > self.balances[account] - self.holds.total(account):
            raise Refused("insufficient")
        before, self.minimums[account] = self.minimums[account], minimum
        return {"before": before}

    def close(self, command):
        # An account with a minimum has at least that much in it, so it is `not_empty`.
        account = self._changeable_customer(command)
        if self.balances[account] or self.holds.total(account):
            raise Refused("not_empty")
        self.closed.add(account)
        self.payments.end_all_of(account)
        return {}

    def hold(self, command):
        amount = checked_amount(command["amount"])
        account = self._changeable(command)
        self._refuse_short(account, amount)
        return {"hold": self.holds.add(account, amount)}

    def release(self, command):
        account = self.holds.find(command["hold"]).account
        self._refuse_foreign(account)
        self.holds.end(command["hold"])
        return {}

    def capture(self, command):
        # No check of the money: it was set aside when the hold was made.
        account, amount = self.holds.find(command["hold"])
        self._refuse_foreign(account)
        self._refuse_frozen(account)
        self._refuse_over_daily_limit(account, amount)
        self.holds.end(command["hold"])
        self._change(account, -amount)
        return self._left_in(account)

    def list_holds(self, command):
        count = asked_first(command)
        account = self._usable(command["account"])
        return {"holds": self.holds.listed(account)[:count]}

    def available(self, command):
        return {"available": self._available(self._usable(command["account"]))}

    def set_fee(self, command):
        rate = checked_amount(command["rate"], least=0)
        kind = command["kind"]
        before, self.fee_rates[kind] = self.fee_rates[kind], rate
        return {"before": before}

    def interest(self, command):
        rate = checked_amount(command["rate"])
        due = self._interest_due(rate)
        paid = sum(due.values())
        if paid:
            self._refuse_frozen(BANK)
        self._change(BANK, -paid)
        for account, amount in due.items():
            self._change(account, amount)
        return {"paid": paid, **self._left_in(BANK)}

    def next_day(self, command):
        self.day += 1
        self.left_today.clear()
        return {"day": self.day, "failed": self._run_payments()}

    def schedule(self, command):
        amount = checked_amount(command["amount"])
        day = checked_day(command["day"], self.day)
        source, target = self._both_ends(command)
        self._refuse_closed(source, target)
        self._refuse_foreign(source)
        return {"payment": self.payments.add(source, target, amount, day)}

    def cancel_payment(self, command):
        self._refuse_foreign(self.payments.find(command["payment"]).source)
        self.payments.end(command["payment"])
        return {}

    def list_payments(self, command):
        return {"payments": self.payments.listed()[:asked_first(command)]}

    def set_daily_limit(self, command):
        amount = command["amount"]
        if amount is not None:
            checked_amount(amount, least=0)
        account = self._changeable_customer(command)
        before, self.daily_limits[account] = self.daily_limits.get(account), amount
        return {"before": before}

    def set_owner(self, command):
        owner = command["owner"]
        if owner is not None:
            owner = given_name(owner)
        account = self._changeable(command)
        before, self.owners[account] = self.owners.get(account), owner
        return {"before": before}

    def _run_payments(self):
        """Runs the payments of today as `transfer` commands and drops them; says which were refused."""
        failed = []
        for number in self.payments.due(self.day):
            payment = self.payments.find(number)
            self.payments.end(number)
            # The permission was needed to plan it: it is given in the name of whoever owns the account now.
            owner = self.owners.get(payment.source)
            try:
                self._run({"do": "transfer", **payment.fields(), "by": owner})
            except Refused as refusal:
                failed.append({"payment": number, "error": refusal.code})
        return failed

    def _both_ends(self, command):
        """The two different accounts that money is to move between."""
        source = self._existing(command["from"])
        target = self._existing(command["to"])
        self._refuse_same(source, target)
        return source, target

    def _listed_accounts(self, count):
        """The first `count` names, or all for None, of the accounts that lists of accounts hold."""
        return sorted(self.balances.keys() - self.closed, key=account_order)[:count]

    def _interest_due(self, rate):
        """What each account that can get interest gets, in the order of lists of accounts."""
        receivers = sorted(self.balances.keys() - {BANK}, key=account_order)
        return {name: share_of(self.balances[name], rate) for name in receivers if self.balances[name] > 0}

    def _add_account(self, name):
        self.balances[name] = 0
        self.histories[name] = []
        self.limits[name] = 0
        self.minimums[name] = 0

    def _move_account(self, old, new):
        """Moves all that is kept under the name of an open account to its new name, and leaves nothing under the old one."""
        for kept in (self.balances, self.histories, self.limits, self.minimums, self.daily_limits, self.left_today, self.owners):
            if old in kept:
                kept[new] = kept.pop(old)
        if old in self.frozen:
            self.frozen.remove(old)
            self.frozen.add(new)
        self.holds.rename(old, new)
        self.payments.rename(old, new)

    def _existing(self, account):
        """The account that a command looks up, by exactly the name it has."""
        if account not in self.balances:
            raise Refused("unknown_account")
        return account

    def _usable(self, account):
        """The account that a command looks up to do more than read it."""
        self._refuse_closed(self._existing(account))
        return account

    def _changeable(self, command):
        """The open account that the command names in `account`, to take out of or change it."""
        account = self._usable(command["account"])
        self._refuse_foreign(account)
        return account

    def _changeable_customer(self, command):
        """Like `_changeable`, for what cannot be done with `bank`."""
        account = self._existing(command["account"])
        self._refuse_bank(account)
        self._refuse_closed(account)
        self._refuse_foreign(account)
        return account

    def _refuse_bad_batch(self, command):
        """Refuses a batch with a command that cannot be inside one."""
        if any(each.get("do") in NOT_IN_BATCH for each in command["commands"]):
            raise Refused("bad_command")

    def _refuse_foreign(self, account):
        """Refuses if the account has an owner and someone else, or nobody, gives the command."""
        owner = self.owners.get(account)
        if owner is not None and self.by != owner:
            raise Refused("not_allowed")

    def _refuse_same(self, *accounts):
        """Refuses if an account is named twice."""
        if len(set(accounts)) < len(accounts):
            raise Refused("same_account")

    def _refuse_bank(self, account):
        """Refuses what cannot be done with `bank`."""
        if account == BANK:
            raise Refused("reserved")

    def _refuse_closed(self, *accounts):
        """Refuses if any of these accounts is closed."""
        if not self.closed.isdisjoint(accounts):
            raise Refused("closed")

    def _refuse_frozen(self, account):
        """Refuses if no money may be taken out of the account."""
        if account in self.frozen:
            raise Refused("frozen")

    def _pay_out(self, amount, source, received=()):
        """Moves money out of `source` and charges the fee; or refuses and changes nothing.

        `received` says which account gets how much of the amount, as pairs, in the order of their entries.
        """
        fee = 0 if source == BANK else part_of(amount, self.fee_rates[FEE_OF.get(self.running, self.running)])
        self._refuse_closed(source, *(target for target, _ in received))
        self._refuse_foreign(source)
        self._refuse_frozen(source)
        self._refuse_over_daily_limit(source, amount)
        self._refuse_short(source, amount + fee)
        self._change(source, -amount)
        for target, share in received:
            self._change(target, share)
        self._change(source, -fee, kind="fee")
        self._change(BANK, fee, kind="fee")

    def _refuse_over_daily_limit(self, account, amount):
        """Refuses if this much must not leave the account today."""
        limit = self.daily_limits.get(account)
        if limit is not None and self.left_today.get(account, 0) + amount > limit:
            raise Refused("over_daily_limit")

    def _refuse_short(self, account, amount):
        """Refuses if this much cannot be taken out of the account."""
        available = self._available(account)
        if available is not None and amount > available:
            raise Refused("insufficient")

    def _change(self, account, amount, kind=None):
        """Adds `amount`, negative for money leaving, to a balance and records it unless it is zero.

        The entry is of the given kind, or else of the running command.
        """
        if not amount:
            return
        self.balances[account] += amount
        if amount < 0 and kind != "fee":
            self.left_today[account] = self.left_today.get(account, 0) - amount
        self.entries_recorded += 1
        entry = {"number": self.entries_recorded, "kind": kind or self.running, "amount": amount, "balance": self.balances[account], "day": self.day}
        self.histories[account].append(entry)

    def _available(self, account):
        """How much can be taken out: the balance plus any credit, less money set aside or kept. None if unlimited.

        A minimum above 0 is kept, and then there is no credit.
        """
        if account == BANK:
            return None
        credit = -self.minimums[account] or self.limits[account]
        return self.balances[account] + credit - self.holds.total(account)

    def _left_in(self, account):
        """The field that every command taking money out of an account answers with."""
        return {"left": self._available(account)}

    def _balance_of(self, account):
        return {"balance": self.balances[account]}
