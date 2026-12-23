"""The accounts and their money, kept in memory. All money is in whole cents."""

from holds import Holds
from payments import Payment, Payments
from refusal import Refused

BANK = "bank"  # there from the start; has no limit and takes the fees
FEE_KIND = "fee"
RATE_WHOLE = 10_000  # a rate is in hundredths of a percent
SPLIT_FEE_KIND = "transfer"  # a split costs what one transfer costs


def _list_order(name):
    """Sort key: `bank` first, then without regard to case, then plain text."""
    return name != BANK, name.casefold(), name


def _divide(amount, weights):
    """Shares of `amount` by weight, in whole cents that add up to `amount`.

    Each is rounded down; the cents left go to those that lost the most, the
    earlier one first among equals.
    """
    whole = sum(weights)
    parts = [divmod(amount * weight, whole) for weight in weights]
    shares = [share for share, _ in parts]
    # The sort is stable, also with `reverse`.
    by_loss = sorted(range(len(parts)), key=lambda at: parts[at][1], reverse=True)
    for at in by_loss[: amount - sum(shares)]:
        shares[at] += 1
    return shares


class Bank:
    def __init__(self):
        self._balances = {}
        self._entries = {}
        self._frozen = set()
        self._closed = set()
        self._limits = {}  # how far below zero a balance may go
        self._minimums = {}  # by account; what must stay, not in here: 0
        self._last_number = 0  # one numbering over all accounts
        self._audit = []  # names of the accepted commands that do not only read
        self._fee_rates = {}  # by kind; a kind not in here has rate 0
        self._holds = Holds()
        self._payments = Payments()
        self._day = 1
        self._daily_limits = {}  # by account; not in here or None: no limit
        self._left_today = {}  # what counts against the daily limit, by account
        self._owners = {}  # by account; not in here or None: no owner
        self.open(BANK)

    def today(self):
        return self._day

    def next_day(self):
        """Go to the next day and return its number."""
        self._day += 1
        self._left_today.clear()
        return self._day

    def note_command(self, name):
        self._audit.append(name)

    def audit(self):
        """The names of the noted commands, oldest first."""
        return list(self._audit)

    def accounts(self):
        """All accounts not closed, with balance, as every list of them is sorted."""
        names = sorted(self._balances.keys() - self._closed, key=_list_order)
        return [(name, self._balances[name]) for name in names]

    def total(self):
        return sum(self._balances.values())

    def has(self, account):
        return account in self._balances

    def check_free(self, name):
        """Refuse a name that an account has, also a closed one."""
        if self.has(name):
            raise Refused("exists")

    def open(self, account):
        self.check_free(account)
        self._balances[account] = 0
        self._entries[account] = []
        self._limits[account] = 0

    def rename(self, account, name):
        """Give the account the free `name`; all that belongs to it moves along."""
        self._move_state(account, name)
        self._holds.rename(account, name)
        self._payments.rename(account, name)

    def _move_state(self, old, new):
        """Move what is kept by account name. A closed account is not renamed."""
        for by_name in (
            self._balances,
            self._entries,
            self._limits,
            self._minimums,
            self._daily_limits,
            self._left_today,
            self._owners,
        ):
            if old in by_name:
                by_name[new] = by_name.pop(old)
        if old in self._frozen:
            self._frozen.remove(old)
            self._frozen.add(new)

    def is_closed(self, account):
        return account in self._closed

    def close(self, account):
        """Close for good. What is planned for later with it must end here."""
        if (
            self._balances[account] != 0
            or self._holds.total(account)
            or self._minimum(account)
        ):
            raise Refused("not_empty")
        self._closed.add(account)
        self._payments.end_all_of(account)

    def set_limit(self, account, limit):
        """Set the credit limit and return the one that was valid until now."""
        if account != BANK and self._spare(account, limit) < 0:
            raise Refused("insufficient")
        before = self._limits[account]
        self._limits[account] = limit
        return before

    def set_minimum(self, account, amount):
        """Set what must stay in the account and return the minimum until now."""
        # 0 asks for nothing, so also an account below zero can be set to it.
        if amount > 0 and amount > self._unheld(account):
            raise Refused("insufficient")
        before = self._minimum(account)
        self._minimums[account] = amount
        return before

    def _minimum(self, account):
        return self._minimums.get(account, 0)

    def set_daily_limit(self, account, amount):
        """Set the limit per day, None for none, and return the one until now."""
        before = self._daily_limits.get(account)
        self._daily_limits[account] = amount
        return before

    def owner(self, account):
        """The name of the owner, None if there is none."""
        return self._owners.get(account)

    def set_owner(self, account, owner):
        """Set the owner, None for none, and return the one until now."""
        before = self.owner(account)
        self._owners[account] = owner
        return before

    def set_fee(self, kind, rate):
        """Set the fee rate and return the one that was valid until now."""
        before = self._fee_rates.get(kind, 0)
        self._fee_rates[kind] = rate
        return before

    def freeze(self, account):
        self._frozen.add(account)

    def unfreeze(self, account):
        self._frozen.discard(account)

    def balance(self, account):
        return self._balances[account]

    def left(self, account):
        """How much could still be taken out; None if there is no end to it."""
        if account == BANK:
            return None
        return self._spare(account, self._limits[account])

    def _spare(self, account, limit):
        """What can be taken out with the credit limit `limit`.

        A minimum above 0 must stay in the account and takes the credit away.
        """
        minimum = self._minimum(account)
        credit = -minimum if minimum else limit
        return self._unheld(account) + credit

    def _unheld(self, account):
        """The balance without the money on hold."""
        return self._balances[account] - self._holds.total(account)

    def hold(self, account, amount):
        """Set money aside and return the number of this hold."""
        self._check_enough(account, amount)
        return self._holds.add((account, amount))

    def has_hold(self, number):
        return self._holds.has(number)

    def hold_account(self, number):
        account, _ = self._holds.get(number)
        return account

    def holds(self, account):
        return self._holds.of(account)

    def release(self, number):
        self._holds.end(number)

    def capture(self, number, kind):
        """Take the held money out, without fee, and return the account."""
        account, amount = self._holds.get(number)
        # Cannot be `insufficient`: the money was set aside.
        # May be `frozen` or `over_daily_limit`.
        self._change(account, -amount, kind)
        self._holds.end(number)
        return account

    def schedule(self, source, target, amount, day):
        """Plan a transfer and return the number of this payment."""
        return self._payments.add(Payment(source, target, amount, day))

    def has_payment(self, number):
        return self._payments.has(number)

    def payment_source(self, number):
        return self._payments.get(number).source

    def cancel_payment(self, number):
        self._payments.end(number)

    def payments(self):
        """Number and payment of all still to come, highest number first."""
        return self._payments.highest_first()

    def take_due_payments(self):
        """Today's payments, lowest number first; they are no longer to come."""
        return self._payments.take_due(self._day)

    def history(self, account):
        """The entries of the account, oldest first."""
        return list(self._entries[account])

    def deposit(self, account, amount, kind):
        self._change(account, amount, kind)

    def withdraw(self, account, amount, kind):
        self._take(account, amount, kind)

    def transfer(self, source, target, amount, kind):
        self._take(source, amount, kind, [(target, amount)])

    def split(self, source, receivers, amount, kind):
        """Divide `amount` over the (account, weight) pairs; return the shares."""
        targets, weights = zip(*receivers)
        shares = _divide(amount, weights)
        received = zip(targets, shares)
        self._take(source, amount, kind, received, fee_kind=SPLIT_FEE_KIND)
        return shares

    def pay_interest(self, rate, kind):
        """Pay interest out of `bank` and return the sum of it."""
        shares = self._interest_shares(rate)
        paid = sum(share for _, share in shares)
        # `bank` first: if it is frozen, nothing has changed yet.
        self._change(BANK, -paid, kind)
        for account, share in shares:
            self._change(account, share, kind)
        return paid

    def _interest_shares(self, rate):
        """Who gets interest and how much, rounded down, as accounts are listed."""
        return [
            (account, balance * rate // RATE_WHOLE)
            for account, balance in self.accounts()
            if account != BANK and balance > 0
        ]

    def _take(self, payer, amount, kind, received=(), fee_kind=None):
        """Take money out of `payer` and charge the fee.

        `received` says which account gets how much of it. The fee is that of
        `fee_kind`, by default of `kind`.
        """
        fee = self._fee(payer, amount, fee_kind or kind)
        # Before anything moves, and before the errors that follow `frozen`.
        self._check_not_frozen(payer)
        self._check_daily_limit(payer, amount)  # the fee does not count
        self._check_enough(payer, amount + fee)
        self._change(payer, -amount, kind)
        for target, part in received:
            self._change(target, part, kind)
        self._change(payer, -fee, FEE_KIND)
        self._change(BANK, fee, FEE_KIND)

    def _fee(self, payer, amount, kind):
        """The fee on `amount`, rounded up; `bank` pays none."""
        if payer == BANK:
            return 0
        rate = self._fee_rates.get(kind, 0)
        return -(-amount * rate // RATE_WHOLE)

    def _check_enough(self, account, amount):
        left = self.left(account)
        if left is not None and amount > left:
            raise Refused("insufficient")

    def _check_not_frozen(self, account):
        """Refuse to take money out of a frozen account."""
        if account in self._frozen:
            raise Refused("frozen")

    def _check_daily_limit(self, account, leaving):
        limit = self._daily_limits.get(account)
        if limit is not None and self._left_today.get(account, 0) + leaving > limit:
            raise Refused("over_daily_limit")

    def _count_leaving(self, account, leaving):
        """Refuse what is over the daily limit, else count it for today."""
        self._check_daily_limit(account, leaving)
        self._left_today[account] = self._left_today.get(account, 0) + leaving

    def _change(self, account, amount, kind):
        """The one place that changes a balance, so every change is recorded."""
        if amount == 0:
            return
        if amount < 0:
            self._check_not_frozen(account)
            if kind != FEE_KIND:
                self._count_leaving(account, -amount)
        self._balances[account] += amount
        self._last_number += 1
        entry = {
            "number": self._last_number,
            "kind": kind,
            "amount": amount,
            "balance": self._balances[account],
            "day": self._day,
        }
        self._entries[account].append(entry)
