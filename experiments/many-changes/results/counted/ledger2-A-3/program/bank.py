"""The accounts and the rules their money follows. All money is in whole cents.

A part of an amount is rounded to whole cents against the holder of the account:
what the holder gets is rounded down, what the holder has to pay is rounded up.
The shares of a split are the exception: they add up to the amount, see `shares`.
"""

from copy import deepcopy

from days import Days
from errors import Refused
from history import History
from holds import Holds
from owners import Owners
from payments import Payments
from renaming import rename_key

BANK = "bank"  # the bank's own account: it gets the fees and never runs short
FEE_KINDS = ("withdraw", "transfer")  # the commands that can cost a fee
RATE_UNITS = 10_000  # a rate is in hundredths of a percent of the amount


def name_order(name):
    """Sort key for account names: the bank's own comes first.

    Among the others, case counts only between otherwise equal names.
    """
    return name != BANK, name.casefold(), name


class Bank:
    """Keeps every account's balance and history in memory, and the audit list.

    Balances are changed by `_change` only, so that no change goes unrecorded, no
    closed account's balance changes, no money leaves a frozen account and no
    money but fees leaves an account beyond its daily limit. A command that could
    be refused for another reason, or that changes several accounts, has to check
    for closed accounts, permission and frozen payers itself first: `closed` precedes
    `not_allowed`, which precedes `frozen`, which precedes `over_daily_limit`, which
    precedes `insufficient`, and a refused command must leave nothing half done.

    A command that names an account, other than to read it, has to refuse a
    closed one, by `_check_usable` or `_check_not_closed`. A command that takes money
    out of an account, sets its money aside or changes anything else about it has to
    refuse all but its owner: `_check_usable` and `_check_customer` do so, any other
    way needs `_check_allowed`. Lists of accounts have
    to take their names from `names`, which leaves the closed ones out.

    Whatever is kept under the name of an account has to be moved by `rename`.

    Undo and a refused batch rebuild the bank by giving the accepted commands
    anew. So all state has to be set up in `reset`, and what a command does may
    depend on nothing but that state and the command itself.
    """

    def __init__(self):
        self.reset()

    def reset(self):
        """Put the bank back to how it was before the first command."""
        self._balances = {}
        self._limits = {}  # how far below zero each balance may go
        self._minimums = {}  # what must stay in each account; 0 for nothing
        self._frozen = set()
        self._closed = set()  # their names stay taken and their history readable
        self._history = History()
        self._holds = Holds()
        self._days = Days()
        self._payments = Payments()
        self._owners = Owners()
        self._kind = None
        self._by = None  # who gives the present command
        self._accepted = []  # the accepted commands that do not only read
        self._rates = dict.fromkeys(FEE_KINDS, 0)
        self.open(BANK)

    def start_command(self, kind, by=None):
        """Record the changes that follow under this kind, as given by `by`."""
        self._kind = kind
        self._by = by

    def note_accepted(self, command):
        """Keep an accepted command, for the audit list and for undo."""
        self._accepted.append(deepcopy(command))  # a batch holds further objects

    def audit(self):
        """Return the names of the noted commands, oldest first."""
        return [command["do"] for command in self._accepted]

    def take_back(self):
        """Reset the bank; return the commands to give anew, all but the last."""
        if not self._accepted:
            raise Refused("nothing_to_undo")
        return self.start_over()[:-1]

    def start_over(self):
        """Reset the bank; return the commands to give anew to restore it."""
        accepted = self._accepted
        self.reset()
        return accepted

    def open(self, name):
        if name in self._balances:
            raise Refused("exists")
        self._balances[name] = 0
        self._limits[name] = 0
        self._minimums[name] = 0

    def rename(self, old, new):
        """Give the account a new name, which everything about it then uses."""
        self.balance(old)  # an unknown account is refused before anything else
        if new in self._balances:
            raise Refused("exists")
        self._check_customer(old)
        # A closed account is never renamed, so `_closed` needs no change.
        for mapping in (self._balances, self._limits, self._minimums):
            rename_key(mapping, old, new)
        if old in self._frozen:
            self._frozen.remove(old)
            self._frozen.add(new)
        for records in (
            self._history,
            self._holds,
            self._days,
            self._payments,
            self._owners,
        ):
            records.rename(old, new)

    def balance(self, name):
        if name not in self._balances:
            raise Refused("unknown_account")
        return self._balances[name]

    def names(self):
        """Return the names of the accounts that are not closed, in order.

        The bank's own account is one of them.
        """
        return sorted(self._balances.keys() - self._closed, key=name_order)

    def total(self):
        """Return the sum of all balances."""
        return sum(self._balances.values())

    def history(self, name):
        self.balance(name)  # refuses an unknown account
        return self._history.entries(name)

    def summary(self, day):
        """Return what the day did to every account that is not closed, in order."""
        # type() rather than isinstance(): JSON true is a bool, an int subclass.
        if type(day) is not int or not 1 <= day <= self._days.today:
            raise Refused("bad_day")
        return [
            {"account": name, **self._history.day_summary(name, day)}
            for name in self.names()
        ]

    def left(self, name):
        """Return how much money can still be taken out of the account.

        The answer is None for the bank's own account, which has no such bound.

        That is the balance less any money set aside, and then less the minimum
        of the account or, if that is 0, plus any credit. Fees and limits per day
        do not count.
        """
        if name == BANK:
            return None
        return self._unheld(name) - self._floor(name)

    def set_limit(self, name, limit):
        """Let the balance go down to `-limit`; return the limit valid until now."""
        # No balance changes, so a frozen account may be given a new limit.
        self._check_usable(name)
        if name != BANK and self._unheld(name) < -limit:
            raise Refused("insufficient")
        before = self._limits[name]
        self._limits[name] = limit
        return before

    def set_minimum(self, name, minimum):
        """Keep this much in the account; return the minimum valid until now."""
        # No balance changes, so a frozen account may be given a new minimum.
        self._check_customer(name)
        # A minimum of 0 asks for nothing, so one who is in credit debt may set it.
        if minimum > 0 and self._unheld(name) < minimum:
            raise Refused("insufficient")
        before = self._minimums[name]
        self._minimums[name] = minimum
        return before

    def set_daily_limit(self, name, limit):
        """Limit what may leave the account in a day; return the old limit."""
        # No balance changes, so a frozen account may be given a new limit.
        self._check_customer(name)
        return self._days.set_limit(name, limit)

    def next_day(self):
        """Go to the next day and run its payments.

        Return the number of the day and a list of the refused payments.
        """
        day = self._days.start_next()
        return day, self._run_payments(day)

    def set_fee(self, kind, rate):
        """Set the fee rate of a command; return the rate valid until now."""
        # A tuple is searched by equality, so a `kind` such as a list is fine.
        if kind not in FEE_KINDS:
            raise Refused("unknown_command")
        before = self._rates[kind]
        self._rates[kind] = rate
        return before

    def set_owner(self, name, owner):
        """Give the account an owner or none; return the one valid until now."""
        # No balance changes, so a frozen account may be given a new owner.
        self._check_usable(name)
        return self._owners.set_owner(name, owner)

    def freeze(self, name):
        self._check_usable(name)
        self._frozen.add(name)

    def unfreeze(self, name):
        self._check_usable(name)
        self._frozen.discard(name)

    def close(self, name):
        """Close the account for good.

        Whatever is planned for a later time with this account, on either side,
        has to be dropped here without having happened.
        """
        self._check_customer(name)
        # Closing drops the payments to this account, which changes their payers.
        for payer in self._payments.payers_to(name):
            self._check_allowed(payer)
        self._check_not_frozen(name)
        # An account with a minimum has at least that much, so it is not empty.
        if self.balance(name) != 0 or self._holds.total(name) != 0:
            raise Refused("not_empty")
        self._payments.drop_account(name)
        self._closed.add(name)

    def hold(self, name, amount):
        """Set money aside; return the number of the hold."""
        # No balance changes, so money in a frozen account may be put on hold.
        self._check_usable(name)
        self._check_covered(name, amount)
        return self._holds.add(name, amount)

    def release(self, number):
        """End the hold; a closed account has none, a frozen one may release."""
        name, _ = self._holds.get(number)
        self._check_allowed(name)
        self._holds.end(number)

    def capture(self, number):
        """End the hold and take its money out; return the account's name."""
        name, amount = self._holds.get(number)
        self._check_allowed(name)
        # The money was judged when it was put on hold. A frozen account is
        # refused here, and then the hold stays.
        self._change(name, -amount)
        self._holds.end(number)
        return name

    def holds(self, name):
        self.balance(name)  # refuses an unknown account
        return self._holds.entries(name)

    def deposit(self, name, amount):
        return self._change(name, amount)

    def withdraw(self, name, amount):
        self._check_usable(name)  # before the fee and the money are judged
        self._pay_out("withdraw", name, amount)
        return self.balance(name)

    def transfer(self, source, target, amount):
        self._check_parties(source, target)
        self._check_allowed(source)
        self._pay_out("transfer", source, amount, [(target, amount)])

    def split(self, source, targets, shares):
        """Move each share from the source to the target in the same position."""
        self._check_parties(source, *targets)
        self._check_allowed(source)
        # One payment as far as the fee and the daily limit are concerned.
        receipts = list(zip(targets, shares))
        self._pay_out("transfer", source, sum(shares), receipts)

    def schedule(self, source, target, amount, day):
        """Plan a transfer for a later day; return the number of the payment."""
        # type() rather than isinstance(): JSON true is a bool, an int subclass.
        if type(day) is not int or day <= self._days.today:
            raise Refused("bad_day")
        # Frozen accounts and missing money are judged when the day has come.
        self._check_parties(source, target)
        self._check_allowed(source)
        return self._payments.add(source, target, amount, day)

    def cancel_payment(self, number):
        self._check_allowed(self._payments.get(number)["from"])
        self._payments.cancel(number)

    def payments(self):
        return self._payments.entries()

    def pay_interest(self, rate):
        """Pay interest out of the bank; return the sum of it."""
        due = self._interest_due(rate)
        paid = sum(due.values())
        # The bank pays first: if it is frozen, it refuses before anything changes.
        self._change(BANK, -paid)
        for name, interest in due.items():
            self._change(name, interest)
        return paid

    def _interest_due(self, rate):
        """Return the interest of every account that is to get some, in order.

        Those are the accounts with money in them, but for the bank's own.
        """
        return {
            name: self.balance(name) * rate // RATE_UNITS
            for name in self.names()
            if name != BANK and self.balance(name) > 0
        }

    def _run_payments(self, day):
        """Transfer what is planned for the day; return the refused payments."""
        self.start_command("transfer")  # the entries are those of a transfer
        failed = []
        for number, payment in self._payments.take_due(day):
            source, target = payment["from"], payment["to"]
            try:
                # Not by `transfer`: a payment that is due needs no permission.
                self._check_parties(source, target)
                amount = payment["amount"]
                self._pay_out("transfer", source, amount, [(target, amount)])
            except Refused as refusal:
                failed.append({"payment": number, "error": refusal.code})
        return failed

    def _pay_out(self, fee_kind, payer, amount, receipts=()):
        """Take the amount from the payer and charge the fee of `fee_kind`.

        The receipts say who gets how much of the amount, as (name, share) pairs.
        """
        fee = self._fee(fee_kind, payer, amount)
        self._check_not_frozen(payer)  # money may reach a frozen account
        self._days.check_within_limit(payer, amount)  # the fee does not count
        self._check_covered(payer, amount + fee)
        self._change(payer, -amount)
        for receiver, share in receipts:
            self._change(receiver, share)
        # The fee comes after all entries of the command itself.
        self._change(payer, -fee, kind="fee")
        self._change(BANK, fee, kind="fee")

    def _fee(self, kind, payer, amount):
        """Return the fee the payer owes on the amount, rounded up to whole cents."""
        if payer == BANK:
            return 0
        return (amount * self._rates[kind] + RATE_UNITS - 1) // RATE_UNITS

    def _unheld(self, name):
        """Return the balance less the money on hold."""
        return self.balance(name) - self._holds.total(name)

    def _floor(self, name):
        """Return how low the balance less the money on hold may go."""
        # A minimum above 0 takes the place of the credit limit.
        return self._minimums[name] or -self._limits[name]

    def _check_covered(self, name, amount):
        """Refuse an amount that is more than can be taken out of the account."""
        left = self.left(name)
        if left is not None and amount > left:
            raise Refused("insufficient")

    def _check_parties(self, source, *targets):
        """Refuse accounts that money cannot go between."""
        names = (source, *targets)
        # All accounts must be known before anything else is judged.
        for name in names:
            self.balance(name)
        if len(set(names)) < len(names):
            raise Refused("same_account")
        self._check_not_closed(*names)

    def _check_customer(self, name):
        """Refuse the unknown, the bank's own, a closed one and all but the owner."""
        self.balance(name)  # an unknown account is refused before anything else
        if name == BANK:
            raise Refused("reserved")
        self._check_not_closed(name)
        self._check_allowed(name)

    def _check_usable(self, name):
        """Refuse an unknown account, a closed one and all but the owner."""
        self.balance(name)  # refuses an unknown account
        self._check_not_closed(name)
        self._check_allowed(name)

    def _check_not_closed(self, *names):
        if not self._closed.isdisjoint(names):
            raise Refused("closed")

    def _check_allowed(self, name):
        """Refuse to go on if the account is someone else's."""
        self._owners.check_allowed(name, self._by)

    def _check_not_frozen(self, name):
        """Refuse to go on with an account that is frozen."""
        if name in self._frozen:
            raise Refused("frozen")

    def _change(self, name, amount, kind=None):
        kind = kind or self._kind
        self._check_not_closed(name)
        if amount < 0:
            self._check_not_frozen(name)
        balance = self.balance(name) + amount
        if amount < 0 and kind != "fee":
            self._days.spend(name, -amount)
        self._balances[name] = balance
        self._history.record(name, self._days.today, kind, amount, balance)
        return balance
