from collections import Counter
from fractions import Fraction

from days import Days
from errors import Refused
from holds import Holds
from owners import PROGRAM, Owners

# The account that gets the fees and pays the interest. It always exists and
# always has enough money.
BANK = "bank"

# An interest rate counts these parts of a balance: hundredths of a percent.
RATE_PARTS = 10_000

# The kind of the changes that pay a fee.
FEE = "fee"


class Accounts:
    """The balances of all accounts, in whole cents, and what belongs to them.

    That is their histories, freezes, limits, minimums, holds, closings, days
    and owners.

    `kind` is what a change of a balance is recorded as in the history.
    A `fee` goes from the account the money leaves to the bank.

    Whatever else leaves an account counts towards its daily limit.

    An account may go below zero as far as its credit limit, unless it has a
    minimum above 0: then the limit does not count and the minimum has to stay.

    Money on hold stays in the balance but counts as gone wherever `_spare`
    decides whether an account has enough.

    A closed account only answers `balance` and `history`. Whatever else names
    an account has to refuse a closed one, and lists take `_listed_names`.

    `by` is who gives the command. Money leaves an owned account, and anything
    else about it changes, only if `by` is its owner; `_change_balances` sees to
    the first, `_changeable_balance` or `refuse_stranger` to the rest. Putting
    money in and reading need no permission.

    Whatever is kept under the name of an account has to move in `rename`.
    """

    def __init__(self):
        self._balances = {}
        self._histories = {}
        self._frozen = set()
        self._closed = set()
        # How far below zero each balance may go.
        self._limits = {}
        # What must stay in each account; 0 for no minimum.
        self._minimums = {}
        self._holds = Holds()
        self._days = Days()
        self._owners = Owners()
        # Entries are numbered over all accounts together.
        self._last_number = 0
        self.open(BANK)

    def open(self, name):
        self._refuse_closed(name)
        self._refuse_taken(name)
        self._balances[name] = 0
        self._histories[name] = []
        self._limits[name] = 0
        self._minimums[name] = 0

    def rename(self, name, new_name, by):
        """Gives the account a new name and leaves the old one unused."""
        # Refuses a closed account, a stranger or an unknown account.
        self._changeable_balance(name, by)
        # The order of these checks is the order of the errors.
        self._refuse_bank(name)
        self._refuse_taken(new_name)
        tables = (self._balances, self._histories, self._limits, self._minimums)
        for table in tables:
            table[new_name] = table.pop(name)
        if name in self._frozen:
            self._frozen.remove(name)
            self._frozen.add(new_name)
        self._holds.rename_account(name, new_name)
        self._days.rename_account(name, new_name)
        self._owners.rename_account(name, new_name)

    def balance(self, name):
        if name not in self._balances:
            raise Refused("unknown_account")
        return self._balances[name]

    def listing(self):
        """Every account with its balance, in the order of all account lists."""
        return [
            {"account": name, "balance": self._balances[name]}
            for name in self._listed_names()
        ]

    def summary(self, day):
        """What each account held and moved on the day, in the order of all lists."""
        return [
            {"account": name, **_day_figures(self._histories[name], day)}
            for name in self._listed_names()
        ]

    def total(self):
        return sum(self._balances.values())

    def history(self, name):
        """The entries of the account, oldest first."""
        self.balance(name)  # Refuses an unknown account.
        return list(self._histories[name])

    def freeze(self, name, by):
        self._changeable_balance(name, by)
        self._frozen.add(name)

    def unfreeze(self, name, by):
        self._changeable_balance(name, by)
        self._frozen.discard(name)

    def set_owner(self, name, owner, by):
        """`owner` is a person's name, None for no owner."""
        self._changeable_balance(name, by)
        self._owners.set(name, owner)

    def set_limit(self, name, limit, by):
        balance = self._changeable_balance(name, by)
        lowest = _lowest_balance(limit, self._minimums[name])
        if self._lacks_money(name, balance, lowest):
            raise Refused("insufficient")
        self._limits[name] = limit

    def set_minimum(self, name, minimum, by):
        balance = self._changeable_balance(name, by)
        # The order of these checks is the order of the errors.
        self._refuse_bank(name)
        lowest = _lowest_balance(self._limits[name], minimum)
        if self._lacks_money(name, balance, lowest):
            raise Refused("insufficient")
        self._minimums[name] = minimum

    @property
    def today(self):
        return self._days.today

    def next_day(self):
        """Goes to the next day and returns its number."""
        return self._days.start_next()

    def set_daily_limit(self, name, limit, by):
        """`limit` is what may leave the account in one day, None for no limit."""
        self._changeable_balance(name, by)
        self._refuse_bank(name)
        self._days.set_limit(name, limit)

    def close(self, name, by):
        balance = self._changeable_balance(name, by)
        # The order of these checks is the order of the errors.
        self._refuse_bank(name)
        # A minimum above 0 is always in the balance, so this refuses it too.
        if balance != 0 or self._holds.total_on(name) != 0:
            raise Refused("not_empty")
        self._closed.add(name)

    def available(self, name):
        """What can still be taken out of the account."""
        balance = self._open_balance(name)
        return self._spare(name, balance, self._lowest_balance_of(name))

    def hold(self, name, amount, by):
        """Sets money aside and returns the number of the new hold."""
        balance_without_amount = self._changeable_balance(name, by) - amount
        lowest = self._lowest_balance_of(name)
        if self._lacks_money(name, balance_without_amount, lowest):
            raise Refused("insufficient")
        return self._holds.add(name, amount)

    def release(self, number, by):
        self.refuse_stranger(by, self._holds.find(number).account)
        self._holds.end(number)

    def capture(self, number, kind, by):
        """Ends the hold and takes its money out of the account."""
        hold = self._holds.find(number)
        self._change_balances(
            [(hold.account, -hold.amount, kind)], by, ending_hold=number
        )
        self._holds.end(number)

    def deposit(self, name, amount, kind):
        # Nothing leaves an account, so nobody's permission is needed.
        self._change_balances([(name, amount, kind)], by=None)
        return self._balances[name]

    def withdraw(self, name, amount, kind, by, fee=0):
        self._change_balances(
            [(name, -amount, kind), *_fee_changes(name, fee)], by
        )
        return self._balances[name]

    def transfer(self, sender, receiver, amount, kind, by, fee=0):
        self.send(sender, [(receiver, amount)], kind, by, fee)

    def send(self, sender, shares, kind, by, fee=0):
        """Moves money from one account to others, all of it or nothing.

        `shares` are (receiver, amount) pairs, in the order of their entries.
        """
        # Checked first: `same_account` comes before the errors of the changes.
        self.check_parties(sender, [receiver for receiver, _ in shares], by)
        total = sum(amount for _, amount in shares)
        # The sender stands first, which is also the order of the entries.
        self._change_balances(
            [
                (sender, -total, kind),
                *((receiver, amount, kind) for receiver, amount in shares),
                *_fee_changes(sender, fee),
            ],
            by,
        )

    def check_parties(self, sender, receivers, by):
        """Refuses names that money sent by `by` could never go between."""
        names = [sender, *receivers]
        # The order of these checks is the order of the errors.
        if len(set(names)) < len(names):
            raise Refused("same_account")
        self._refuse_closed(*names)
        self.refuse_stranger(by, sender)
        for name in names:
            self.balance(name)  # Refuses an unknown account.

    def pay_interest(self, rate, kind):
        """Pays interest out of the bank and returns the sum of all of it."""
        payments = [
            (name, _interest(self._balances[name], rate), kind)
            for name in self._interest_receivers()
        ]
        paid = sum(amount for _, amount, _ in payments)
        # The bank stands first, which is also the order of the entries.
        self._change_balances([(BANK, -paid, kind), *payments], by=PROGRAM)
        return paid

    def refuse_stranger(self, by, name):
        """For changes to an account that move no money, and to what is its."""
        self._owners.refuse_stranger(by, name)

    def _change_balances(self, changes, by, ending_hold=None):
        """The only way to change balances: all of the changes or none of them.

        `changes` are (name, amount, kind) triples, in the order of their
        entries. One account may be named by several of them.
        The money of `ending_hold` is free for these changes; ending that hold
        is up to the caller.
        """
        # The order of these checks is the order of the errors.
        # All names at once: `closed` comes before any `unknown_account`.
        self._refuse_closed(*(name for name, _, _ in changes))
        # A fee never leaves an account without the money it is the fee for.
        for name in _counted_leaving(changes):
            self.refuse_stranger(by, name)
        new_balances = self._balances_after(changes)
        if any(amount != 0 and name in self._frozen for name, amount, _ in changes):
            raise Refused("frozen")
        if any(
            self._days.is_over_limit(name, amount)
            for name, amount in _counted_leaving(changes).items()
        ):
            raise Refused("over_daily_limit")
        if any(
            self._lacks_money(
                name, new_balance, self._lowest_balance_of(name), ending_hold
            )
            for name, new_balance in new_balances.items()
        ):
            raise Refused("insufficient")
        for name, amount, kind in changes:
            self._record_change(name, amount, kind)

    def _lowest_balance_of(self, name):
        return _lowest_balance(self._limits[name], self._minimums[name])

    def _spare(self, name, balance, lowest, ending_hold=None):
        """What the account could still give with this and its lowest balance."""
        return balance - lowest - self._holds.total_on(name, leaving_out=ending_hold)

    def _lacks_money(self, name, balance, lowest, ending_hold=None):
        return name != BANK and self._spare(name, balance, lowest, ending_hold) < 0

    def _refuse_closed(self, *names):
        if any(name in self._closed for name in names):
            raise Refused("closed")

    def _refuse_taken(self, name):
        """Refuses a name that an account has, be it open or closed."""
        if name in self._balances:
            raise Refused("exists")

    def _refuse_bank(self, name):
        if name == BANK:
            raise Refused("reserved")

    def _open_balance(self, name):
        """The balance, for every use but reading it and the history."""
        self._refuse_closed(name)
        return self.balance(name)

    def _changeable_balance(self, name, by):
        """The balance, for changing anything about the account."""
        self._refuse_closed(name)
        self.refuse_stranger(by, name)
        return self.balance(name)

    def _listed_names(self):
        """The names in every list of accounts, in the order of those lists."""
        return sorted(self._balances.keys() - self._closed, key=_name_order)

    def _interest_receivers(self):
        """The names that get interest, in the order of all account lists."""
        return [
            name
            for name in self._listed_names()
            if name != BANK
            and name not in self._frozen
            and self._balances[name] > 0
        ]

    def _balances_after(self, changes):
        """What each named account would hold after all of the changes."""
        new_balances = {}
        for name, amount, _ in changes:
            new_balances[name] = new_balances.get(name, self.balance(name)) + amount
        return new_balances

    def _record_change(self, name, amount, kind):
        """Applies one checked change, so that no change goes unrecorded."""
        if amount == 0:
            return
        self._balances[name] += amount
        if _counts_as_leaving(amount, kind):
            self._days.count_leaving(name, -amount)
        self._last_number += 1
        self._histories[name].append(
            {
                "number": self._last_number,
                "kind": kind,
                "amount": amount,
                "balance": self._balances[name],
                "day": self._days.today,
            }
        )


def _name_order(name):
    """Sort key: by name regardless of case, then by plain text."""
    return name.casefold(), name


def _lowest_balance(limit, minimum):
    """How low a balance may go with this credit limit and minimum."""
    return minimum if minimum > 0 else -limit


def _counts_as_leaving(amount, kind):
    """Whether a change counts towards the daily limit."""
    return amount < 0 and kind != FEE


def _counted_leaving(changes):
    """How much of each account's money the changes count as leaving it."""
    leaving = Counter()
    for name, amount, kind in changes:
        if _counts_as_leaving(amount, kind):
            leaving[name] -= amount
    return leaving


def _day_figures(entries, day):
    """The fields of a day summary, from all entries of one account."""
    start = _balance_before(entries, day)
    of_day = [entry for entry in entries if entry["day"] == day]
    money_in = sum(entry["amount"] for entry in of_day if entry["amount"] > 0)
    # `out` is just what counts towards the daily limit.
    money_out = sum(
        -entry["amount"]
        for entry in of_day
        if _counts_as_leaving(entry["amount"], entry["kind"])
    )
    # Fees that come in, to the bank, are part of `money_in`.
    fees = sum(
        -entry["amount"]
        for entry in of_day
        if entry["kind"] == FEE and entry["amount"] < 0
    )
    end = start + money_in - money_out - fees
    return {"start": start, "in": money_in, "out": money_out, "fees": fees, "end": end}


def _balance_before(entries, day):
    """The balance before the first entry of the day or of any later one."""
    earlier = (entry["balance"] for entry in reversed(entries) if entry["day"] < day)
    return next(earlier, 0)


def _interest(balance, rate):
    """In whole cents; exactly half a cent goes to the even cent."""
    # round() of a Fraction is exact and rounds halves to even.
    return round(Fraction(balance * rate, RATE_PARTS))


def _fee_changes(payer, fee):
    """The changes that pay the fee; the bank pays none."""
    if payer == BANK:
        return []
    return [(payer, -fee, FEE), (BANK, fee, FEE)]
