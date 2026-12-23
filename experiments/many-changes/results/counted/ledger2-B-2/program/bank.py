"""The accounts, their money and the commands accepted so far, kept in memory."""

from days import Days
from holds import Holds
from payments import Payment, Payments
from refusal import Refused
from shares import divide
from summary import day_figures

# The account that always exists, never runs short of money and receives the fees.
BANK = "bank"
# Stands as `by` for what the program does itself, which needs no permission. No request can
# carry it, as it is no JSON value.
PROGRAM = object()
# A rate is in hundredths of a percent, so this rate would be the whole amount.
RATE_OF_WHOLE = 10_000


def part_rounded_up(cents, rate):
    """Return the part of the amount that `rate` gives, rounded up to whole cents."""
    return -(-cents * rate // RATE_OF_WHOLE)


def part_rounded_down(cents, rate):
    """Return the part of the amount that `rate` gives, rounded down to whole cents."""
    return cents * rate // RATE_OF_WHOLE


def name_order(name):
    """Sort key for every list of accounts: the bank, then by name regardless of case and as text."""
    return name != BANK, name.casefold(), name


class Bank:
    def __init__(self):
        self._start_over()

    def _start_over(self):
        """Put everything back to how it is before the first command."""
        self._balances = {}
        self._owners = {}
        self._histories = {}
        self._frozen = set()
        self._closed = set()
        self._limits = {}
        self._minimums = {}
        self._holds = Holds()
        self._days = Days()
        self._payments = Payments()
        self._last_number = 0
        self._accepted = []
        self._fee_rates = {"withdraw": 0, "transfer": 0}
        self.open(BANK)

    def note_accepted(self, request):
        """Remember an accepted command that does more than read, for the audit and for undo."""
        self._accepted.append(dict(request))

    def audit(self):
        """Return the names of the noted commands, oldest first."""
        return [request["do"] for request in self._accepted]

    def take_back_last(self):
        """Start over and return the noted requests that are to be carried out again."""
        if not self._accepted:
            raise Refused("nothing_to_undo")
        return self.take_back_all()[:-1]

    def take_back_all(self):
        """Start over and return all noted requests, so that they can be carried out again."""
        noted = self._accepted
        self._start_over()
        return noted

    def open(self, account):
        if account in self._balances:
            raise Refused("exists")
        self._balances[account] = 0
        self._histories[account] = []
        self._limits[account] = 0
        self._minimums[account] = 0
        self._owners[account] = None

    def rename(self, account, name, by):
        """Give an account another name; all that is kept under the old one moves to the new."""
        self.balance(account)  # refuses an unknown account
        if name in self._balances:
            raise Refused("exists")
        if account == BANK:
            raise Refused("reserved")
        self._check_may_change(by, account)  # not closed, so nothing to move in self._closed
        tables = (self._balances, self._histories, self._limits, self._minimums, self._owners)
        for table in tables:
            table[name] = table.pop(account)
        if account in self._frozen:
            self._frozen.remove(account)
            self._frozen.add(name)
        for keeper in (self._holds, self._days, self._payments):
            keeper.rename(account, name)

    def balance(self, account):
        if account not in self._balances:
            raise Refused("unknown_account")
        return self._balances[account]

    def accounts(self):
        """Return every account that is not closed with its balance, in name order."""
        return [{"account": name, "balance": self._balances[name]} for name in self._listed()]

    def summary(self, day):
        """Return the figures of one day for every account that is not closed, in name order."""
        self._days.check_reached(day)
        return [
            {"account": name, **day_figures(self._histories[name], day)} for name in self._listed()
        ]

    def _listed(self):
        """Return the names that lists of accounts show, in their order."""
        return sorted(self._balances.keys() - self._closed, key=name_order)

    def total(self):
        """Return the sum of all balances."""
        return sum(self._balances.values())

    def left(self, account):
        """Return how much money could still be taken out; None means there is no end to it."""
        balance = self.balance(account)  # refuses an unknown account
        if account == BANK:
            return None
        return balance - self._lowest_allowed(account) - self._holds.total(account)

    def _lowest_allowed(self, account):
        """Return the lowest balance allowed; a minimum above 0 puts the credit limit aside."""
        return self._minimums[account] or -self._limits[account]

    def available(self, account):
        """Answer how much can still be taken out; unlike `left` refused for a closed account."""
        self.balance(account)  # refuses an unknown account
        self._check_not_closed(account)
        return self.left(account)

    def _check_enough(self, account, cents):
        """Refuse if the (existing) account cannot spare this much."""
        left = self.left(account)
        if left is not None and cents > left:
            raise Refused("insufficient")

    def hold(self, account, cents, by):
        """Set money aside and return the number of the hold."""
        self.balance(account)  # refuses an unknown account
        self._check_may_change(by, account)
        self._check_enough(account, cents)
        return self._holds.add(account, cents)

    def holds(self, account):
        """Return the holds on the account that have not ended."""
        self.balance(account)  # refuses an unknown account
        self._check_not_closed(account)
        return self._holds.of(account)

    def hold_account(self, number):
        """Return the account that a hold is on."""
        return self._holds.get(number).account

    def release(self, number, by):
        account = self.hold_account(number)  # refuses an unknown hold
        self._check_allowed(by, account)  # a closed account has no holds
        self._holds.end(number)

    def capture(self, number, kind, by):
        """End a hold and take its money, which is sure to be there, out of the account."""
        account, cents = self._holds.get(number)
        self._check_allowed(by, account)
        self._check_not_frozen(cents, account)
        self._days.check_limit(account, cents)
        self._holds.end(number)
        self._change(account, -cents, kind)

    def _check_not_closed(self, *accounts):
        """Refuse if any of these (existing) accounts is closed."""
        if self._closed.intersection(accounts):
            raise Refused("closed")

    def _check_allowed(self, by, *accounts):
        """Refuse unless `by` may change each of these (existing) accounts."""
        if by is PROGRAM:
            return
        if any(self._owners[account] not in (None, by) for account in accounts):
            raise Refused("not_allowed")

    def _check_may_change(self, by, *accounts):
        """Refuse if any of these (existing) accounts is closed or `by` may not change it."""
        self._check_not_closed(*accounts)
        self._check_allowed(by, *accounts)

    def set_owner(self, account, owner, by):
        """Set the owner, None for no owner, and return the one until then."""
        self.balance(account)  # refuses an unknown account
        self._check_may_change(by, account)
        before = self._owners[account]
        self._owners[account] = owner
        return before

    def close(self, account, by):
        """Close an empty account for good; its balance and history can still be read."""
        balance = self.balance(account)  # refuses an unknown account
        if account == BANK:
            raise Refused("reserved")
        self._check_not_closed(account)
        # Closing also ends the payments planned to the account, which changes their payers.
        self._check_allowed(by, account, *self._payments.payers_to(account))
        if balance != 0 or self._holds.of(account) or self._minimums[account] > 0:
            raise Refused("not_empty")
        self._closed.add(account)
        self._payments.drop_of(account)

    def set_limit(self, account, limit, by):
        """Set how far below zero the balance may go and return the limit until then."""
        balance = self.balance(account)  # refuses an unknown account
        self._check_may_change(by, account)
        if account != BANK and balance - self._holds.total(account) < -limit:
            raise Refused("insufficient")
        before = self._limits[account]
        self._limits[account] = limit
        return before

    def next_day(self):
        """Go to the next day and return its number."""
        return self._days.next()

    def schedule(self, source, target, cents, day, by):
        """Plan a transfer for a later day and return its number."""
        self._days.check_later(day)  # a bad day comes before anything about the accounts
        self._check_transfer_parties(source, [target], by)
        return self._payments.add(Payment(source, target, cents, day))

    def cancel_payment(self, number, by):
        payer = self._payments.get(number).source  # refuses an unknown payment
        self._check_allowed(by, payer)  # a closed account has no planned payments
        self._payments.cancel(number)

    def payments(self):
        """Return the payments still to come."""
        return self._payments.listed()

    def take_due_payments(self):
        """Remove and return today's payments, in the order they are to be tried."""
        return self._payments.take_due(self._days.today)

    def set_daily_limit(self, account, cents, by):
        """Set how much may leave the account in one day and return the limit until then."""
        self._check_may_set_rule(by, account)
        return self._days.set_limit(account, cents)

    def _check_may_set_rule(self, by, account):
        """Refuse if `by` may not set a rule for the account that the bank cannot have."""
        self.balance(account)  # refuses an unknown account
        if account == BANK:
            raise Refused("reserved")
        self._check_may_change(by, account)

    def set_minimum(self, account, cents, by):
        """Set what must stay in the account and return the minimum until then."""
        self._check_may_set_rule(by, account)
        # A minimum of 0 is none, so it is accepted also on an overdrawn account.
        if cents > 0 and cents > self.balance(account) - self._holds.total(account):
            raise Refused("insufficient")
        before = self._minimums[account]
        self._minimums[account] = cents
        return before

    def set_fee(self, kind, rate):
        """Set the fee rate of a kind of command and return the rate until then."""
        before = self._fee_rates[kind]
        self._fee_rates[kind] = rate
        return before

    def _fee(self, payer, cents, kind):
        """Return the fee for money leaving `payer`; the bank pays none."""
        if payer == BANK:
            return 0
        return part_rounded_up(cents, self._fee_rates[kind])

    def history(self, account):
        """Return the entries of the account, oldest first."""
        self.balance(account)  # refuses an unknown account
        return [dict(entry) for entry in self._histories[account]]

    def freeze(self, account, by):
        self.balance(account)  # refuses an unknown account
        self._check_may_change(by, account)
        self._frozen.add(account)

    def unfreeze(self, account, by):
        self.balance(account)  # refuses an unknown account
        self._check_may_change(by, account)
        self._frozen.discard(account)

    def _check_not_frozen(self, cents, account):
        """Refuse to take money out of the account if it is frozen; money may always reach it."""
        if cents != 0 and account in self._frozen:
            raise Refused("frozen")

    def deposit(self, account, cents, kind):
        self.balance(account)  # an unknown account is refused before anything else
        self._check_not_closed(account)
        return self._change(account, cents, kind)

    def _check_can_take(self, account, cents, fee):
        """Refuse if the amount and its fee cannot be taken out of the (existing) account."""
        self._check_not_frozen(cents, account)
        # The fee does not count against the daily limit.
        self._days.check_limit(account, cents)
        self._check_enough(account, cents + fee)

    def _charge(self, payer, fee):
        """Move the fee to the bank, the paying account first."""
        self._change(payer, -fee, "fee")
        self._change(BANK, fee, "fee")

    def withdraw(self, account, cents, kind, by):
        self.balance(account)  # an unknown account is refused before anything else
        self._check_may_change(by, account)
        fee = self._fee(account, cents, kind)
        self._check_can_take(account, cents, fee)
        self._change(account, -cents, kind)
        self._charge(account, fee)
        return self.balance(account)

    def pay_interest(self, rate, kind):
        """Pay interest out of the bank and return the sum paid."""
        due = self._interest_due(rate)
        paid = sum(due.values())
        self._check_not_frozen(paid, BANK)
        # The account the money leaves comes first, so that its entry does.
        self._change(BANK, -paid, kind)
        for account, cents in due.items():
            self._change(account, cents, kind)
        return paid

    def _interest_due(self, rate):
        """Return the interest of every account that can earn some, in name order."""
        earning = self._balances.keys() - {BANK}
        return {
            account: part_rounded_down(self._balances[account], rate)
            for account in sorted(earning, key=name_order)
            if self._balances[account] > 0
        }

    def _change(self, account, cents, kind):
        """Change a balance and record it; every change of a balance goes through here."""
        balance = self.balance(account) + cents
        self._balances[account] = balance
        # Counted here so that every command does, whether or not a limit is set yet.
        if cents < 0 and kind != "fee":
            self._days.note_leaving(account, -cents)
        if cents != 0:
            self._record(account, kind, cents, balance)
        return balance

    def _record(self, account, kind, cents, balance):
        self._last_number += 1
        entry = {"number": self._last_number, "kind": kind, "amount": cents, "balance": balance}
        entry["day"] = self._days.today
        self._histories[account].append(entry)

    def _check_transfer_parties(self, source, targets, by):
        """Refuse if money can never go from the one account to all of the others."""
        accounts = [source, *targets]
        # All accounts must exist before any other reason to refuse is looked at.
        for account in accounts:
            self.balance(account)
        if len(set(accounts)) < len(accounts):
            raise Refused("same_account")
        self._check_not_closed(*accounts)
        self._check_allowed(by, source)  # putting money into a target needs no permission

    def transfer(self, source, target, cents, kind, by):
        self._send(source, [target], [cents], kind, by)

    def split(self, source, weighted, cents, kind, by):
        """Divide the amount over (account, weight) pairs and return the shares in their order."""
        targets = [account for account, _ in weighted]
        shares = divide(cents, [weight for _, weight in weighted])
        self._send(source, targets, shares, kind, by)
        return shares

    def _send(self, source, targets, shares, kind, by):
        """Move each share from the source to its target, for the fee of one transfer."""
        self._check_transfer_parties(source, targets, by)
        cents = sum(shares)
        fee = self._fee(source, cents, "transfer")
        self._check_can_take(source, cents, fee)
        # The account the money leaves comes first, so that its entry does.
        self._change(source, -cents, kind)
        for target, share in zip(targets, shares):
            self._change(target, share, kind)
        self._charge(source, fee)
