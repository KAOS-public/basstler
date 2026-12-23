"""The accounts and the rules that depend on what they hold."""

from days import Days
from errors import Refused
from holds import Hold, Holds
from payments import Payment, Payments
from renaming import move_key
from splitting import divide
from summary import summarize

# The account that collects the fees. It always exists and never runs short.
BANK = "bank"
# The kind of the entries for fees, which no daily limit counts.
FEE = "fee"
FEE_KINDS = ("withdraw", "transfer")
# Rates of fees and interest are in hundredths of a percent: this many make the whole amount.
RATE_OF_WHOLE = 10_000


def name_order(name):
    """The sort key for every list of accounts.

    `bank` comes first. For the others, upper and lower case do not count; names
    equal but for that go by plain text.
    """
    return name != BANK, name.casefold(), name


class Bank:
    """Accounts kept in memory. All money is in whole cents."""

    def __init__(self):
        self._balances = {}
        self._histories = {}
        self._frozen = set()
        self._closed = set()
        self._owners = {}
        self._credit_limits = {}
        self._minimums = {}
        self._holds = Holds()
        self._days = Days()
        self._payments = Payments()
        self._last_number = 0
        self._kind = None
        self._by = None
        self._accepted = []
        self._fee_rates = dict.fromkeys(FEE_KINDS, 0)
        self.open(BANK)

    def record_as(self, kind):
        """Name the kind of the entries for the balance changes that follow."""
        self._kind = kind

    def act_as(self, person):
        """Name who gives the commands that follow; None for nobody."""
        self._by = person

    def log_accepted(self, do):
        """Keep the name of an accepted command for the audit."""
        self._accepted.append(do)

    def accepted_commands(self):
        """The names given to `log_accepted`, oldest first."""
        return list(self._accepted)

    def open(self, account):
        if account in self._balances:
            raise Refused("exists")
        self._balances[account] = 0
        self._histories[account] = []
        self._credit_limits[account] = 0
        self._minimums[account] = 0

    def rename(self, account, name):
        """Give the account a new name; nothing is left under the old one.

        A freeze does not stand in the way. Whatever is kept under the name of
        an account has to be moved here.
        """
        self.balance(account)
        if name in self._balances:
            raise Refused("exists")
        if account == BANK:
            raise Refused("reserved")
        self._require_open_and_allowed(account)
        for by_name in (
            self._balances,
            self._histories,
            self._credit_limits,
            self._minimums,
            self._owners,
        ):
            move_key(by_name, account, name)
        if account in self._frozen:
            self._frozen.remove(account)
            self._frozen.add(name)
        self._holds.rename_account(account, name)
        self._days.rename_account(account, name)
        self._payments.rename_account(account, name)

    def balance(self, account):
        if account not in self._balances:
            raise Refused("unknown_account")
        return self._balances[account]

    def listed_accounts(self):
        """The names for any list of accounts: all but the closed, sorted."""
        return sorted(self._balances.keys() - self._closed, key=name_order)

    def accounts(self):
        """All accounts that are not closed, with their balances."""
        return [
            {"account": name, "balance": self._balances[name]}
            for name in self.listed_accounts()
        ]

    def summary(self, day):
        """What happened on `day` to each account that is not closed."""
        self._days.require_begun(day)
        return [
            {"account": name, **summarize(self._histories[name], day, FEE)}
            for name in self.listed_accounts()
        ]

    def total(self):
        """The sum of all balances."""
        return sum(self._balances.values())

    def close(self, account):
        """Close an empty account for good; its name stays taken.

        A freeze does not stand in the way, as no money is taken out. Whatever is
        planned for later with this account has to be dropped here.
        """
        if account == BANK:
            raise Refused("reserved")
        self._require_open_and_allowed(account)
        if (
            self._balances[account] != 0
            or self._holds.total(account)
            or self._minimums[account]
        ):
            raise Refused("not_empty")
        self._payments.drop_account(account)
        self._closed.add(account)

    def _require_open(self, *accounts):
        """Refuse unless all these accounts exist and none of them is closed."""
        for account in accounts:
            self.balance(account)
        if not self._closed.isdisjoint(accounts):
            raise Refused("closed")

    def _require_allowed(self, account):
        """Refuse if the account has an owner who did not give the command."""
        owner = self._owners.get(account)
        if owner is not None and owner != self._by:
            raise Refused("not_allowed")

    def _require_open_and_allowed(self, account):
        """What every command that acts on an account asks first."""
        self._require_open(account)
        self._require_allowed(account)

    def set_owner(self, account, owner):
        """Give the account an owner, None for none; return the one until now."""
        self._require_open_and_allowed(account)
        before = self._owners.get(account)
        self._owners[account] = owner
        return before

    def freeze(self, account):
        self._require_open_and_allowed(account)
        self._frozen.add(account)

    def unfreeze(self, account):
        self._require_open_and_allowed(account)
        self._frozen.discard(account)

    def _require_unfrozen(self, account):
        """Refuse if no money may be taken out of the account."""
        if account in self._frozen:
            raise Refused("frozen")

    def set_limit(self, account, limit):
        """Let the balance go down to -limit; return the limit valid until now."""
        self._require_open_and_allowed(account)
        # No limit can be too low for the balance of `bank`, which has none.
        if account != BANK and self._unheld(account) < -limit:
            raise Refused("insufficient")
        before = self._credit_limits[account]
        self._credit_limits[account] = limit
        return before

    def set_minimum(self, account, amount):
        """Keep `amount` in the account; return the minimum valid until now.

        A freeze does not stand in the way. 0 stands for no minimum.
        """
        if account == BANK:
            raise Refused("reserved")
        self._require_open_and_allowed(account)
        # An account on credit can still be told that it has no minimum.
        if amount and amount > self._unheld(account):
            raise Refused("insufficient")
        before = self._minimums[account]
        self._minimums[account] = amount
        return before

    def next_day(self):
        """Go to the next day and run its payments.

        Return the number of the day and the payments that were refused.
        """
        today = self._days.next_day()
        return today, self._run_payments(today)

    def _run_payments(self, day):
        """Transfer what is due, by rising number; drop what is refused.

        Permission was asked when a payment was planned, so none is needed now.
        """
        self.record_as("transfer")
        failed = []
        for number, payment in self._payments.take_due(day):
            try:
                self._send(payment.source, [(payment.target, payment.amount)])
            except Refused as refusal:
                failed.append({"payment": number, "error": refusal.code})
        return failed

    def schedule(self, source, target, amount, day):
        """Plan a transfer for a later day and return its number.

        A freeze or a lack of money does not stand in the way yet.
        """
        # type() first: True is an int to Python, not to us.
        if type(day) is not int or day <= self._days.today:
            raise Refused("bad_day")
        self._require_distinct_accounts(source, target)
        self._require_allowed(source)
        return self._payments.add(Payment(source, target, amount, day))

    def cancel_payment(self, number):
        payment = self._payments.find(number)
        self._require_allowed(payment.source)
        self._payments.end(number)

    def payments(self):
        """The payments still to come, highest number first."""
        return self._payments.listed()

    def set_daily_limit(self, account, amount):
        """Limit what may leave the account in a day; return the limit until now.

        None stands for no limit. A freeze does not stand in the way.
        """
        if account == BANK:
            raise Refused("reserved")
        self._require_open_and_allowed(account)
        return self._days.set_limit(account, amount)

    def set_fee(self, kind, rate):
        """Set the fee rate of a command; return the rate valid until now."""
        before = self._fee_rates[kind]
        self._fee_rates[kind] = rate
        return before

    def _fee(self, kind, payer, amount):
        """The fee for taking `amount` out of `payer`, rounded up."""
        if payer == BANK:
            return 0
        # Floor division of the negated product rounds up, without floats.
        return -(-amount * self._fee_rates[kind] // RATE_OF_WHOLE)

    def deposit(self, account, amount):
        self._require_open(account)
        self._change(account, amount)
        return self._balances[account]

    def pay_interest(self, rate):
        """Pay interest out of `bank` and return the sum of it."""
        # Each share is rounded down: it is what the holder gets.
        shares = {
            name: self._balances[name] * rate // RATE_OF_WHOLE
            for name in self.listed_accounts()
            if self._earns_interest(name)
        }
        paid = sum(shares.values())
        # `bank` pays first: if it is frozen, nothing has changed yet.
        self._change(BANK, -paid)
        for name, share in shares.items():
            self._change(name, share)
        return paid

    def _earns_interest(self, account):
        return account != BANK and self._balances[account] > 0

    def history(self, account):
        """The entries of the account, oldest first."""
        self.balance(account)
        return [dict(entry) for entry in self._histories[account]]

    def _change(self, account, amount, kind=None):
        """Add `amount`, which may be negative, to a balance and record it.

        The entry has the given `kind`, or else the one named to `record_as`.

        Every change of a balance goes through here, so a closed account is safe
        from any command, no money can leave a frozen one, and no money beyond
        the daily limit can leave. A command that can be refused for another
        reason afterwards, or changes several balances, has to check before that.
        """
        if amount == 0:
            return
        self._require_open(account)
        if amount < 0:
            self._require_unfrozen(account)
        kind = kind or self._kind
        if amount < 0 and kind != FEE:
            self._days.count_leaving(account, -amount)
        self._balances[account] += amount
        self._last_number += 1
        self._histories[account].append(
            {
                "number": self._last_number,
                "kind": kind,
                "amount": amount,
                "balance": self._balances[account],
                "day": self._days.today,
            }
        )

    def available(self, account):
        """How much could be taken out of the account now; None for no end.

        Credit adds to this; money set aside or kept in the account lowers it.
        """
        self.balance(account)
        if account == BANK:
            return None
        return self._unheld(account) - self._lowest_allowed(account)

    def _unheld(self, account):
        """The balance less all holds."""
        return self._balances[account] - self._holds.total(account)

    def _lowest_allowed(self, account):
        """How far down money can be taken: the minimum, or else the credit."""
        return self._minimums[account] or -self._credit_limits[account]

    def available_if_open(self, account):
        """Like `available`, but a closed account is refused."""
        self._require_open(account)
        return self.available(account)

    def _require_available(self, account, amount):
        """Refuse unless `amount` can be taken out of the account."""
        available = self.available(account)
        if available is not None and amount > available:
            raise Refused("insufficient")

    def hold(self, account, amount):
        """Set money aside and return the number of the hold.

        A freeze does not stand in the way, as no balance changes.
        """
        self._require_open_and_allowed(account)
        self._require_available(account, amount)
        return self._holds.add(Hold(account, amount))

    def release(self, number):
        hold = self._holds.find(number)
        self._require_allowed(hold.account)
        self._holds.end(number)

    def capture(self, number):
        """Take the held money out, without fee; return the account."""
        hold = self._holds.find(number)
        self._require_allowed(hold.account)
        # The money was set aside, so there is enough; a freeze still refuses.
        self._change(hold.account, -hold.amount)
        self._holds.end(number)
        return hold.account

    def holds(self, account):
        """The running holds of the account, highest number first."""
        self._require_open(account)
        return self._holds.of(account)

    def _require_payable(self, payer, amount, fee):
        """Refuse unless `amount` plus `fee` can be taken out of `payer`."""
        self._require_unfrozen(payer)
        # The fee does not count towards the daily limit.
        self._days.require_within_limit(payer, amount)
        self._require_available(payer, amount + fee)

    def _charge(self, payer, fee):
        """Move the fee to `bank`, after the command's own entries."""
        self._change(payer, -fee, kind=FEE)
        self._change(BANK, fee, kind=FEE)

    def withdraw(self, account, amount):
        # A closed account must be refused before anything about its money.
        self._require_open_and_allowed(account)
        fee = self._fee("withdraw", account, amount)
        self._require_payable(account, amount, fee)
        self._change(account, -amount)
        self._charge(account, fee)
        return self._balances[account]

    def _require_distinct_accounts(self, *accounts):
        """Refuse unless money may be sent, or planned to go, between these."""
        # All accounts must exist before any other check.
        for account in accounts:
            self.balance(account)
        if len(set(accounts)) != len(accounts):
            raise Refused("same_account")
        self._require_open(*accounts)

    def transfer(self, source, target, amount):
        self._require_distinct_accounts(source, target)
        self._require_allowed(source)
        self._send(source, [(target, amount)])

    def split(self, source, weighted_targets, amount):
        """Divide `amount` over the targets by weight; return the shares.

        `weighted_targets` holds pairs of account and weight.
        """
        targets, weights = zip(*weighted_targets)
        self._require_distinct_accounts(source, *targets)
        self._require_allowed(source)
        shares = divide(amount, weights)
        self._send(source, list(zip(targets, shares)))
        return shares

    def _send(self, source, receipts):
        """Move money between open accounts, with the fee of one transfer.

        `receipts` holds pairs of target and amount. Permission is settled.
        """
        amount = sum(share for _, share in receipts)
        fee = self._fee("transfer", source, amount)
        self._require_payable(source, amount, fee)
        self._change(source, -amount)
        for target, share in receipts:
            self._change(target, share)
        self._charge(source, fee)
