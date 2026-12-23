"""The accounts and their money, kept in memory."""

from copy import deepcopy

from days import Days
from errors import Refused
from fees import Fees, interest
from holds import Holds
from journal import FEE_ENTRY, Journal
from payments import Payment, Payments
from renaming import move_key, move_member
from shares import divide

# Exists from the start, receives the fees, always has enough money, stays open.
BANK_ACCOUNT = "bank"


def name_order(name):
    """The sort key for every list of accounts that is answered."""
    # The bank stands first. Then case does not count; the name itself decides
    # between otherwise equal ones.
    return name != BANK_ACCOUNT, name.casefold(), name


class Bank:
    def __init__(self):
        self._balances = {BANK_ACCOUNT: 0}
        self._owners = {}  # account -> who alone may dispose of it; None or absent: all
        self._fees = Fees()
        self._limits = {}  # account -> how far below 0 its balance may go, if set
        self._minimums = {}  # account -> what must stay in it, if set
        self._frozen = set()  # accounts that no money may leave
        self._closed = set()  # accounts that only answer balance and history
        self._journal = Journal()
        self._holds = Holds()
        self._days = Days()
        self._payments = Payments()
        self._kind = ""  # what the entries written now are called
        self._by = None  # who gives the command running
        self._accepted = []  # requests of the accepted commands that may change things

    def start_command(self, kind, by=None):
        """Sets who gives the command, and what its balance changes are called."""
        self._kind = kind
        self._by = by

    def record_request(self, request):
        self._accepted.append(deepcopy(request))

    def recorded_requests(self):
        return list(self._accepted)

    def reset(self):
        """Puts everything back to how it was at the very start."""
        self.restore(vars(Bank()))

    def snapshot(self):
        """A copy of everything, to go back to with `restore`."""
        return deepcopy(vars(self))

    def restore(self, snapshot):
        vars(self).update(snapshot)

    def _check_unused(self, name):
        if name in self._balances:
            raise Refused("exists")

    def open(self, account):
        self._check_unused(account)
        self._balances[account] = 0

    def balance(self, account):
        if account not in self._balances:
            raise Refused("unknown_account")
        return self._balances[account]

    def _refuse_if_closed(self, account):
        if account in self._closed:
            raise Refused("closed")

    def _check_open(self, account):
        """Refuses an account that is unknown or closed."""
        self.balance(account)  # refuses an unknown account
        self._refuse_if_closed(account)

    def _check_not_bank_and_open(self, account):
        """For what cannot be done to the bank account or a closed one."""
        if account == BANK_ACCOUNT:
            raise Refused("reserved")
        self._check_open(account)

    def _check_allowed(self, account):
        """Refuses anyone but the owner of an account that has one."""
        owner = self._owners.get(account)
        if owner is not None and self._by != owner:
            raise Refused("not_allowed")

    def _check_may_change(self, account):
        """For what only the owner may do to an account that is open."""
        self._check_open(account)
        self._check_allowed(account)

    def set_owner(self, account, owner):
        """Sets or, with None, removes the owner; returns the one until now."""
        self._check_may_change(account)
        before = self._owners.get(account)
        self._owners[account] = owner
        return before

    def close(self, account):
        self._check_not_bank_and_open(account)
        self._check_allowed(account)
        kept = self._holds.total(account) or self._minimum(account)
        if self._balances[account] or kept:
            raise Refused("not_empty")
        self._closed.add(account)
        self._payments.end_with(account)

    def rename(self, account, name):
        """Gives an open account a name that no account has."""
        self.balance(account)  # an unknown account comes before "exists"
        self._check_unused(name)  # comes before "reserved" and "closed"
        self._check_not_bank_and_open(account)
        self._check_allowed(account)
        move_key(self._balances, account, name)
        move_key(self._owners, account, name)
        move_key(self._limits, account, name)
        move_key(self._minimums, account, name)
        move_member(self._frozen, account, name)
        for records in (self._journal, self._holds, self._days, self._payments):
            records.rename(account, name)

    def _listed_names(self):
        """The names every list of accounts is made of, in its order."""
        return sorted(self._balances.keys() - self._closed, key=name_order)

    def accounts(self):
        """All accounts that are not closed, with their balances."""
        return [
            {"account": name, "balance": self._balances[name]}
            for name in self._listed_names()
        ]

    def summary(self, day):
        """What happened on a day to each account that is not closed."""
        self._days.check_reached(day)
        return [
            {"account": name, **self._journal.summary(name, day)}
            for name in self._listed_names()
        ]

    def total(self):
        return sum(self._balances.values())

    def history(self, account):
        self.balance(account)  # refuses an unknown account
        return self._journal.entries(account)

    def freeze(self, account):
        self._check_may_change(account)
        self._frozen.add(account)

    def unfreeze(self, account):
        self._check_may_change(account)
        self._frozen.discard(account)

    def _limit(self, account):
        return self._limits.get(account, 0)

    def set_limit(self, account, limit):
        """Sets the credit limit and returns the one valid until now."""
        self._check_may_change(account)
        # The bank account may go below any limit.
        if account != BANK_ACCOUNT and self._unheld(account) + limit < 0:
            raise Refused("insufficient")
        before = self._limit(account)
        self._limits[account] = limit
        return before

    def _minimum(self, account):
        return self._minimums.get(account, 0)

    def set_minimum(self, account, minimum):
        """Sets what must stay in an account and returns the minimum until now."""
        self._check_not_bank_and_open(account)
        self._check_allowed(account)
        # 0 asks for nothing, even of an account that is using its credit.
        if minimum and minimum > self._unheld(account):
            raise Refused("insufficient")
        before = self._minimum(account)
        self._minimums[account] = minimum
        return before

    def next_day(self):
        """Goes to the next day and runs its payments.

        Returns the number of the day and the payments that were refused.
        """
        day = self._days.next()
        self.start_command("transfer")  # payments are recorded as transfers
        failed = []
        for number, payment in self._payments.take_due(day):
            try:
                # Permission was needed to plan it, none is needed now.
                self._move(payment.source, payment.target, payment.amount)
            except Refused as refusal:  # a refused move has changed nothing
                failed.append({"payment": number, "error": refusal.code})
        return day, failed

    def set_daily_limit(self, account, limit):
        """Sets the daily limit and returns the one valid until now."""
        self.balance(account)  # refuses an unknown account
        self._check_not_bank_and_open(account)
        self._check_allowed(account)
        return self._days.set_limit(account, limit)

    def _refuse_if_frozen(self, account, amount):
        """Refuses a change of `amount` that takes money out of a frozen account."""
        if amount < 0 and account in self._frozen:
            raise Refused("frozen")

    def set_fee(self, kind, rate):
        """Sets the fee rate of a command and returns the one valid until now."""
        return self._fees.set_rate(kind, rate)

    def _change(self, account, amount, kind=None):
        """The only place a balance changes, so that no change goes unrecorded."""
        self._check_open(account)
        balance = self._balances[account] + amount
        self._refuse_if_frozen(account, amount)
        kind = kind or self._kind
        if amount < 0 and kind != FEE_ENTRY:
            self._days.spend(account, -amount)
        self._balances[account] = balance
        if amount:
            self._journal.record(self._days.today, account, kind, amount, balance)
        return balance

    def deposit(self, account, amount):
        return self._change(account, amount)

    def _unheld(self, account):
        """The balance without the money on hold."""
        return self._balances[account] - self._holds.total(account)

    def _floor(self, account):
        """The lowest that payments and holds may bring the unheld balance to."""
        # A minimum takes the place of the credit limit.
        return self._minimum(account) or -self._limit(account)

    def left(self, account):
        """How much money can still be taken out of the account.

        Credit adds to this; money on hold and a minimum balance lower it, and a
        minimum also cancels the credit. Fees and limits per day do not count here. None stands for no bound, as for the bank account.
        """
        self.balance(account)  # refuses an unknown account
        if account == BANK_ACCOUNT:
            return None
        return self._unheld(account) - self._floor(account)

    def available(self, account):
        """What is left in an account that is open."""
        self._check_open(account)
        return self.left(account)

    def _check_covered(self, account, amount):
        """Refuses to use more money than is left in the account."""
        left = self.left(account)
        if left is not None and amount > left:
            raise Refused("insufficient")

    def _fee(self, kind, payer, amount):
        if payer == BANK_ACCOUNT:
            return 0
        return self._fees.fee(kind, amount)

    def _check_payment(self, payer, amount, fee):
        """Refuses a payment that may not happen, before anything is changed."""
        self._refuse_if_frozen(payer, -amount)  # comes before the next two
        self._days.check(payer, amount)  # without the fee; before "insufficient"
        self._check_covered(payer, amount + fee)

    def _pay_fee(self, payer, fee):
        self._change(payer, -fee, kind=FEE_ENTRY)
        self._change(BANK_ACCOUNT, fee, kind=FEE_ENTRY)

    def withdraw(self, account, amount):
        self._check_may_change(account)
        fee = self._fee("withdraw", account, amount)
        self._check_payment(account, amount, fee)
        self._change(account, -amount)
        self._pay_fee(account, fee)
        return self.balance(account)

    def _check_parties(self, source, *targets):
        """Refuses accounts between which no money can be moved at all."""
        accounts = (source, *targets)
        # All accounts must be known before they are compared or changed.
        for account in accounts:
            self.balance(account)
        if len(set(accounts)) < len(accounts):
            raise Refused("same_account")
        for account in accounts:
            self._refuse_if_closed(account)

    def transfer(self, source, target, amount):
        self._check_parties(source, target)
        self._check_allowed(source)
        self._move(source, target, amount)

    def _move(self, source, target, amount):
        """Transfers between two open accounts, without asking for permission."""
        self._pay_out(source, [(target, amount)])

    def _pay_out(self, source, payouts):
        """Moves money from one open account to others, for one transfer fee.

        `payouts` are pairs of account and amount. Permission is not asked for.
        """
        total = sum(amount for _, amount in payouts)
        fee = self._fee("transfer", source, total)
        self._check_payment(source, total, fee)
        self._change(source, -total)
        for target, amount in payouts:
            self._change(target, amount)
        self._pay_fee(source, fee)

    def split(self, source, recipients, amount):
        """Divides an amount by weight over accounts and returns the shares.

        `recipients` are pairs of account and weight.
        """
        targets = [target for target, _ in recipients]
        self._check_parties(source, *targets)
        self._check_allowed(source)
        shares = divide(amount, [weight for _, weight in recipients])
        self._pay_out(source, list(zip(targets, shares)))
        return shares

    def _earns_interest(self, account):
        """Whether an account that is not closed is to be paid interest."""
        if account == BANK_ACCOUNT:
            return False
        return self._balances[account] > 0

    def pay_interest(self, rate):
        """Pays interest out of the bank account and returns the sum paid."""
        due = {
            name: interest(self._balances[name], rate)
            for name in self._listed_names()
            if self._earns_interest(name)
        }
        paid = sum(due.values())
        # The paying account comes first, so a frozen bank refuses before any change.
        self._change(BANK_ACCOUNT, -paid)
        for name, amount in due.items():
            self._change(name, amount)
        return paid

    def schedule(self, source, target, amount, day):
        """Plans a transfer and returns the number of the payment."""
        self._days.check_later(day)  # comes before the errors of the accounts
        self._check_parties(source, target)
        self._check_allowed(source)
        return self._payments.add(Payment(source, target, amount, day))

    def cancel_payment(self, number):
        self._check_allowed(self._payments.find(number).source)
        self._payments.end(number)

    def payments(self):
        return self._payments.entries()

    def hold(self, account, amount):
        """Sets money aside and returns the number of the hold."""
        self._check_may_change(account)
        self._check_covered(account, amount)
        return self._holds.add((account, amount))

    def holds(self, account):
        self._check_open(account)
        return self._holds.entries(account)

    def release(self, number):
        account, _ = self._holds.find(number)
        self._check_allowed(account)
        self._holds.end(number)

    def capture(self, number):
        """Takes the money of a hold out and returns the account it left."""
        account, amount = self._holds.find(number)
        self._check_allowed(account)
        # The hold covers the amount; what `_change` refuses leaves the hold running.
        self._change(account, -amount)
        self._holds.end(number)
        return account
