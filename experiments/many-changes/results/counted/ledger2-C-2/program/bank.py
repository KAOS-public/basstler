"""The accounts and their money, kept in memory."""

from days import Days
from holds import Holds
from owners import Owners
from payments import Payments
from refusal import Refused

# The account that is there from the start: it takes the fees and never runs out of money.
HOUSE = "bank"
# The kind of the entries of a fee. Money that leaves as a fee does not count for the daily limit.
FEE = "fee"


def part_rounded_up(amount, rate):
    """`rate` hundredths of a percent of the amount, in whole cents, rounded up as it is the holder who pays."""
    return -(-amount * rate // 10_000)


def part_rounded_down(amount, rate):
    """Like `part_rounded_up`, but rounded down as it is the holder who gets it."""
    return amount * rate // 10_000


class Bank:
    def __init__(self):
        self._balances = {}
        self._limits = {}
        self._minimums = {}
        self._histories = {}
        self._last_number = 0
        self._frozen = set()
        self._closed = set()
        self._holds = Holds()
        self._days = Days()
        self._owners = Owners()
        self._payments = Payments()
        self._accepted = []
        self._fee_rates = {"withdraw": 0, "transfer": 0}
        self.open(HOUSE)

    def note_accepted(self, do):
        self._accepted.append(do)

    def accepted(self):
        """The names of the noted commands, oldest first."""
        return self._accepted

    def _require_free(self, name):
        if name in self._balances:
            raise Refused("exists")

    def open(self, name):
        self._require_free(name)
        self._balances[name] = 0
        self._histories[name] = []
        self._limits[name] = 0
        self._minimums[name] = 0

    def rename(self, name, new, giver):
        """Give the account a new name. Whatever is kept under the name of an account has to be moved here."""
        self.balance(name)
        self._require_free(new)
        if name == HOUSE:
            raise Refused("reserved")
        self._require_allowed(name, giver)
        for kept in (self._balances, self._limits, self._minimums, self._histories):
            kept[new] = kept.pop(name)
        if name in self._frozen:
            self._frozen.remove(name)
            self._frozen.add(new)
        self._days.rename(name, new)
        self._owners.rename(name, new)
        self._holds.rename(name, new)
        self._payments.rename(name, new)

    def names(self):
        """The names of all accounts that are not closed, in the order of every list of accounts.

        The bank stands first. Every list of accounts is made from it: filter it, do not sort anew.
        """
        return sorted(self._balances.keys() - self._closed,
                      key=lambda name: (name != HOUSE, name.casefold(), name))

    def balance(self, name):
        if name not in self._balances:
            raise Refused("unknown_account")
        return self._balances[name]

    def _usable_balance(self, name):
        """The balance of an account that a command wants to do more with than read: not of a closed one."""
        balance = self.balance(name)
        if name in self._closed:
            raise Refused("closed")
        return balance

    def _require_allowed(self, name, giver):
        """Require that the account is not closed and that `giver` may take from it or change it.

        Asked by every command that does so, after `closed` and before anything else is judged or changed. What the
        program does by itself (interest, planned payments on their day) does not ask.
        """
        self._usable_balance(name)
        self._owners.require(name, giver)

    def set_owner(self, name, owner, giver):
        """Set the owner of the account and return the one that was valid until now."""
        self._require_allowed(name, giver)
        return self._owners.set(name, owner)

    def close(self, name, giver):
        """Close the account for good. Whatever gets planned for a later time has to be ended here."""
        if name == HOUSE:
            raise Refused("reserved")
        self._require_allowed(name, giver)
        for payer in self._payments.payers_to(name):
            self._owners.require(payer, giver)
        if self._balances[name] != 0 or self._holds.total(name):
            raise Refused("not_empty")
        self._closed.add(name)
        self._payments.end_all_of(name)

    def set_limit(self, name, limit, giver):
        """Set how far below zero the balance may go and return the limit that was valid until now."""
        self._require_allowed(name, giver)
        if self._free(name) < -limit and name != HOUSE:
            raise Refused("insufficient")
        before = self._limits[name]
        self._limits[name] = limit
        return before

    def set_minimum(self, name, minimum, giver):
        """Set how much must stay in the account and return the minimum that was valid until now."""
        if name == HOUSE:
            raise Refused("reserved")
        self._require_allowed(name, giver)
        if minimum and self._free(name) < minimum:
            raise Refused("insufficient")
        before = self._minimums[name]
        self._minimums[name] = minimum
        return before

    def set_daily_limit(self, name, limit, giver):
        """Set how much may leave the account in one day and return the limit that was valid until now."""
        if name == HOUSE:
            raise Refused("reserved")
        self._require_allowed(name, giver)
        return self._days.set_limit(name, limit)

    def today(self):
        return self._days.today

    def next_day(self):
        """Go to the next day, try its payments and return the day and the refused ones."""
        day = self._days.go_on()
        failed = []
        for number, payment in self._payments.take_due(day):
            try:
                self._move(payment["from"], [(payment["to"], payment["amount"])], "transfer")
            except Refused as refusal:
                failed.append({"payment": number, "error": refusal.code})
        return day, failed

    def set_fee(self, kind, rate):
        """Set the fee rate of a command and return the rate that was valid until now."""
        before = self._fee_rates[kind]
        self._fee_rates[kind] = rate
        return before

    def freeze(self, name, giver):
        self._require_allowed(name, giver)
        self._frozen.add(name)

    def unfreeze(self, name, giver):
        self._require_allowed(name, giver)
        self._frozen.discard(name)

    def _require_may_pay(self, name):
        """Require that money may be taken out of the account: asked before anything changes.

        Money may reach any account that is not closed, also a frozen one.
        """
        self._usable_balance(name)
        if name in self._frozen:
            raise Refused("frozen")

    def _free(self, name):
        """The balance less the money on hold."""
        return self.balance(name) - self._holds.total(name)

    def left(self, name):
        """How much could still be taken out: the balance plus any credit, less money set aside or kept.

        A minimum above 0 is kept in the account, and while there is one the credit limit does not count.

        None for the bank, which has no end to it.
        """
        if name == HOUSE:
            return None
        minimum = self._minimums[name]
        credit = 0 if minimum else self._limits[name]
        return self._free(name) + credit - minimum

    def history(self, name):
        """The entries of the account, oldest first."""
        self.balance(name)
        return self._histories[name]

    def _change(self, name, by, kind):
        """The only place where a balance changes, so that no change goes unrecorded or uncounted.

        A command that takes money out asks `_days.require_within_limit` before it changes anything.
        """
        if by == 0:
            return
        if by < 0 and kind != FEE:
            self._days.count(name, -by)
        self._balances[name] += by
        self._last_number += 1
        self._histories[name].append(
            {"number": self._last_number, "kind": kind, "amount": by, "balance": self._balances[name],
             "day": self._days.today})

    def deposit(self, name, amount, kind):
        self._usable_balance(name)
        self._change(name, amount, kind)
        return self._balances[name]

    def _payable_fee(self, name, amount, kind):
        """The fee for taking `amount` out of the account, once it is sure that amount and fee can be taken."""
        self._require_may_pay(name)
        fee = 0 if name == HOUSE else part_rounded_up(amount, self._fee_rates[kind])
        self._days.require_within_limit(name, amount)
        self._require_left(name, amount + fee)
        return fee

    def _require_left(self, name, amount):
        left = self.left(name)
        if left is not None and left < amount:
            raise Refused("insufficient")

    def _charge(self, name, fee):
        self._change(name, -fee, FEE)
        self._change(HOUSE, fee, FEE)

    def withdraw(self, name, amount, kind, giver):
        self._require_allowed(name, giver)
        fee = self._payable_fee(name, amount, kind)
        self._change(name, -amount, kind)
        self._charge(name, fee)
        return self._balances[name]

    def _require_distinct_accounts(self, source, targets):
        """Require accounts to move money between: all existing, all different and none closed."""
        names = [source, *targets]
        for name in names:
            self.balance(name)
        if len(set(names)) < len(names):
            raise Refused("same_account")
        for name in names:
            self._usable_balance(name)

    def schedule(self, source, target, amount, day, giver):
        """Plan a transfer and return its number. Frozen accounts and missing money do not matter yet."""
        self._require_distinct_accounts(source, [target])
        self._owners.require(source, giver)
        return self._payments.add(source, target, amount, day)

    def cancel_payment(self, number, giver):
        self._owners.require(self._payments.find(number)["from"], giver)
        self._payments.end(number)

    def payments(self):
        return self._payments.to_come()

    def transfer(self, source, parts, kind, giver):
        """Move money from one account to others; `parts` holds a pair of account and amount for each of them."""
        self._require_distinct_accounts(source, [target for target, _ in parts])
        self._owners.require(source, giver)
        self._move(source, parts, kind)

    def _move(self, source, parts, kind):
        """Like `transfer`, between accounts that are known to be there, different and not closed.

        However many accounts receive, there is one fee: that of a transfer of the whole amount.
        """
        total = sum(amount for _, amount in parts)
        fee = self._payable_fee(source, total, "transfer")
        self._change(source, -total, kind)
        for target, amount in parts:
            self._change(target, amount, kind)
        self._charge(source, fee)

    def _earns_interest(self, name):
        return name != HOUSE and self._balances[name] > 0

    def pay_interest(self, rate, kind):
        """Pay interest out of the bank to every account that earns it and return the sum."""
        due = {name: part_rounded_down(self._balances[name], rate)
               for name in self.names() if self._earns_interest(name)}
        paid = sum(due.values())
        if paid:
            self._require_may_pay(HOUSE)
        self._change(HOUSE, -paid, kind)
        for name, interest in due.items():
            self._change(name, interest, kind)
        return paid

    def hold(self, name, amount, giver):
        """Set money aside and return the number of the hold. The balance stays, so a frozen account can do it."""
        self._require_allowed(name, giver)
        self._require_left(name, amount)
        return self._holds.add(name, amount)

    def release(self, number, giver):
        name, _ = self._holds.find(number)
        self._require_allowed(name, giver)
        self._holds.end(number)

    def capture(self, number, kind, giver):
        """Take the money of a hold out of its account and return the name of that account."""
        name, amount = self._holds.find(number)
        self._require_allowed(name, giver)
        self._require_may_pay(name)
        self._days.require_within_limit(name, amount)
        self._holds.end(number)
        self._change(name, -amount, kind)
        return name

    def holds(self, name):
        self._usable_balance(name)
        return self._holds.of(name)

    def available(self, name):
        self._usable_balance(name)
        return self.left(name)
