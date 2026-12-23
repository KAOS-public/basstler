"""The accounts and their money, kept in memory. All money is in whole cents."""

from days import Days
from errors import Refused
from holds import Holds
from mappings import move_key
from payments import Payments
from summary import day_summary

HOUSE = "bank"  # the account that always exists, never runs out and gets the fees
FEE_KINDS = ("withdraw", "transfer")  # the commands that can cost a fee
RATE_PARTS = 10_000  # a rate is in hundredths of a percent


def name_order(name):
    """The sort key for every list of accounts: the house first, then by name.

    Case only breaks ties.
    """
    return name != HOUSE, name.casefold(), name


class Bank:
    def __init__(self):
        self._accepted = []  # (run, request) of each changing command, oldest first
        self._reset()

    def _reset(self):
        """The state before any command. All that a command can change is here."""
        self._balances = {}
        self._entries = {}  # per account, oldest first
        self._last_number = 0  # entry numbers count over all accounts
        self._limits = {}  # per account, how far below zero it may go
        self._minimums = {}  # per account, what must stay in it; 0: nothing
        self._owners = {}  # per account that was given one; None: no owner
        self._holds = Holds()
        self._days = Days()
        self._payments = Payments()
        self._frozen = set()  # names of accounts no money may be taken out of
        self._closed = set()  # names of closed accounts, never used again
        self._rates = dict.fromkeys(FEE_KINDS, 0)  # fee rate per command
        self.open(HOUSE)

    def log_command(self, run, request):
        """Keep an accepted command, so that it can be listed and replayed."""
        self._accepted.append((run, request))

    def logged_commands(self):
        return [request["do"] for _, request in self._accepted]

    def undo(self):
        """Take back the last logged command by replaying all those before it."""
        if not self._accepted:
            raise Refused("nothing_to_undo")
        self._accepted.pop()
        self.replay()

    def replay(self):
        """Rebuild the state from the logged commands, dropping all else."""
        self._reset()
        for run, request in self._accepted:
            run(self, request)

    def _check_free(self, name):
        """Refuse a name that an account has, open or closed."""
        if name in self._balances:
            raise Refused("exists")

    def open(self, name):
        self._check_free(name)
        self._balances[name] = 0
        self._entries[name] = []
        self._limits[name] = 0
        self._minimums[name] = 0

    def rename(self, old, new, by):
        """Give an account a new name; nothing is left under the old one."""
        self.balance(old)  # unknown_account comes before exists
        self._check_free(new)
        self._check_not_reserved(old)
        self._check_not_closed(old)
        self._check_allowed(old, by)
        self._move_account(old, new)

    def _move_account(self, old, new):
        # Whatever refers to an account by its name must be moved here.
        # A closed account cannot be renamed, so `_closed` has no part.
        per_account = (self._balances, self._entries, self._limits,
                       self._minimums, self._owners)
        for mapping in per_account:
            move_key(mapping, old, new)
        if old in self._frozen:
            self._frozen.remove(old)
            self._frozen.add(new)
        self._holds.rename(old, new)
        self._days.rename(old, new)
        self._payments.rename(old, new)

    def balance(self, name):
        # A list or object cannot even be looked up.
        if not isinstance(name, str) or name not in self._balances:
            raise Refused("unknown_account")
        return self._balances[name]

    def accounts(self):
        """All accounts not closed, with their balances, in list order."""
        return [{"account": name, "balance": self._balances[name]}
                for name in self._listed_names()]

    def summary(self, day):
        """What each listed account got and gave on a day up to today."""
        self._days.check_reached(day)
        return [{"account": name, **day_summary(self._entries[name], day)}
                for name in self._listed_names()]

    def _listed_names(self):
        """The accounts not closed, in list order."""
        return [name for name in sorted(self._balances, key=name_order)
                if name not in self._closed]

    def total(self):
        return sum(self._balances.values())

    def available(self, name):
        """How much money could still be taken out; None if there is no end."""
        if name == HOUSE:
            return None
        return self._spare(name) - self._floor(name)

    def _floor(self, name):
        """How low the balance without the money on hold may go."""
        # A minimum above 0 has to stay, and then the credit limit is void.
        return self._minimums[name] or -self._limits[name]

    def _spare(self, name):
        """The balance without the money on hold."""
        return self.balance(name) - self._holds.total(name)

    def set_owner(self, name, owner, by):
        """Set or remove the owner and return the one valid until now."""
        self._check_changeable(name, by)
        before = self._owners.get(name)
        self._owners[name] = owner
        return before

    def set_limit(self, name, limit, by):
        """Set the credit limit and return the one valid until now."""
        self._check_changeable(name, by)
        if self._spare(name) < -limit and name != HOUSE:
            raise Refused("insufficient")
        before = self._limits[name]
        self._limits[name] = limit
        return before

    def set_minimum(self, name, minimum, by):
        """Set what must stay in the account; return the one until now."""
        self._check_changeable_ordinary(name, by)
        # 0 asks for nothing, so also an account below zero may set it.
        if minimum > 0 and self._spare(name) < minimum:
            raise Refused("insufficient")
        before = self._minimums[name]
        self._minimums[name] = minimum
        return before

    def next_day(self):
        return self._days.next()

    def schedule(self, source, target, amount, day, by):
        """Plan a transfer for a later day and return its number."""
        self._days.check_later(day)  # before anything about the accounts
        self._check_distinct(source, target)
        self._check_allowed(source, by)
        return self._payments.add(source, target, amount, day)

    def cancel_payment(self, number, by):
        source = self._payments.get(number)["from"]
        self._check_allowed(source, by)
        self._payments.cancel(number)

    def payments(self):
        return self._payments.pending()

    def take_due_payments(self):
        """The payments of today, which are then no longer to come."""
        return self._payments.take_due(self._days.today)

    def set_daily_limit(self, name, limit, by):
        """Set the daily limit and return the one valid until now."""
        self._check_changeable_ordinary(name, by)
        return self._days.set_limit(name, limit)

    def set_fee(self, kind, rate):
        """Set the fee rate of a command and return the one valid until now."""
        before = self._rates[kind]
        self._rates[kind] = rate
        return before

    def _fee(self, payer, amount, kind):
        """The fee for taking `amount` out of `payer`, rounded up."""
        if payer == HOUSE:
            return 0
        return (amount * self._rates.get(kind, 0) + RATE_PARTS - 1) // RATE_PARTS

    def history(self, name):
        self.balance(name)  # refuses an unknown account
        return list(self._entries[name])

    def freeze(self, name, by):
        self._check_changeable(name, by)
        self._frozen.add(name)

    def unfreeze(self, name, by):
        self._check_changeable(name, by)
        self._frozen.discard(name)

    def close(self, name, by):
        """Close an empty account for good; its balance and history stay."""
        self._check_changeable_ordinary(name, by)
        kept = self._holds.of(name) or self._minimums[name]
        if self.balance(name) != 0 or kept:
            raise Refused("not_empty")
        # Whatever gets planned for later must be dropped here, on either side.
        self._payments.drop_account(name)
        self._closed.add(name)

    def _check_not_reserved(self, name):
        """Refuse an account that is unknown or is the house."""
        self.balance(name)  # unknown_account comes before reserved
        if name == HOUSE:
            raise Refused("reserved")

    def _check_not_closed(self, *names):
        if not self._closed.isdisjoint(names):
            raise Refused("closed")

    def _check_usable(self, name):
        """Refuse an account that is unknown or closed."""
        self.balance(name)  # refuses an unknown account
        self._check_not_closed(name)

    def _check_allowed(self, name, by):
        """Refuse unless an owned account is changed by its owner."""
        owner = self._owners.get(name)
        if owner is not None and by != owner:
            raise Refused("not_allowed")

    def _check_changeable(self, name, by):
        """Refuse unless `by` may change this account, which is in use."""
        self._check_usable(name)
        self._check_allowed(name, by)

    def _check_changeable_ordinary(self, name, by):
        """Like `_check_changeable`, for what the house is excluded from."""
        self._check_not_reserved(name)  # comes before closed
        self._check_changeable(name, by)

    def owner(self, name):
        return self._owners.get(name)

    def _check_unfrozen(self, name):
        """Refuse to take money out of a frozen account."""
        if name in self._frozen:
            raise Refused("frozen")

    def _change(self, name, amount, kind):
        """The only place where a balance changes, so each change is recorded."""
        balance = self.balance(name) + amount
        if amount != 0:
            self._check_not_closed(name)
            if amount < 0:
                self._check_unfrozen(name)
            self._count_outflow(name, amount, kind)
            self._balances[name] = balance
            self._record(name, kind, amount, balance)
        return balance

    def _count_outflow(self, name, amount, kind):
        """Count money leaving towards the daily limit; fees do not count."""
        if amount < 0 and kind != "fee":
            self._days.spend(name, -amount)

    def _record(self, name, kind, amount, balance):
        self._last_number += 1
        entry = {"number": self._last_number, "kind": kind,
                 "amount": amount, "balance": balance, "day": self._days.today}
        self._entries[name].append(entry)

    def deposit(self, name, amount, kind):
        self._check_usable(name)
        return self._change(name, amount, kind)

    def _check_can_pay(self, payer, amount, fee):
        """Refuse unless `amount` and `fee` can be taken out of `payer`."""
        self._check_unfrozen(payer)  # comes first
        self._days.check(payer, amount)  # before insufficient; not the fee
        self._check_enough(payer, amount + fee)

    def _check_enough(self, name, amount):
        available = self.available(name)
        if available is not None and amount > available:
            raise Refused("insufficient")

    def _charge(self, payer, fee):
        self._change(payer, -fee, "fee")
        self._change(HOUSE, fee, "fee")

    def withdraw(self, name, amount, kind, by):
        self._check_changeable(name, by)  # before frozen
        fee = self._fee(name, amount, kind)
        self._check_can_pay(name, amount, fee)
        self._change(name, -amount, kind)
        self._charge(name, fee)
        return self.balance(name)

    def _check_distinct(self, *names):
        """Refuse unless money could be planned or moved between these."""
        # All accounts must be known before any later error may apply.
        for name in names:
            self.balance(name)
        if len(set(names)) < len(names):
            raise Refused("same_account")
        self._check_not_closed(*names)

    def transfer(self, source, target, amount, kind, by):
        self._pay_out(source, [(target, amount)], kind, fee_kind=kind, by=by)

    def split(self, source, receipts, kind, by):
        """Pay several accounts at once, for the fee of one transfer."""
        self._pay_out(source, receipts, kind, fee_kind="transfer", by=by)

    def _pay_out(self, source, receipts, kind, fee_kind, by):
        """Move money from `source` to each (account, amount) of `receipts`."""
        self._check_distinct(source, *(target for target, _ in receipts))
        self._check_allowed(source, by)
        total = sum(amount for _, amount in receipts)
        fee = self._fee(source, total, fee_kind)
        self._check_can_pay(source, total, fee)
        # The account the money leaves is recorded first, the fee last.
        self._change(source, -total, kind)
        for target, amount in receipts:
            self._change(target, amount, kind)
        self._charge(source, fee)

    def pay_interest(self, rate, kind):
        """Pay interest out of the house and return the sum paid."""
        due = self._interest_due(rate)
        paid = sum(due.values())
        # The house goes first: if it is frozen, nothing has changed yet.
        self._change(HOUSE, -paid, kind)
        for name, interest in due.items():
            self._change(name, interest, kind)
        return paid

    def _interest_due(self, rate):
        """What each account gets, rounded down, in the order of the lists."""
        return {name: self._balances[name] * rate // RATE_PARTS
                for name in sorted(self._balances, key=name_order)
                if self._earns_interest(name)}

    def _earns_interest(self, name):
        # A closed account has balance 0, so it is left out too.
        return name != HOUSE and self._balances[name] > 0

    def hold(self, name, amount, by):
        """Set money aside, also on a frozen account, and number the hold."""
        self._check_changeable(name, by)
        self._check_enough(name, amount)
        return self._holds.add(name, amount)

    def release(self, number, by):
        name, _ = self._holds.get(number)
        self._check_allowed(name, by)
        self._holds.end(number)

    def capture(self, number, kind, by):
        """End a hold, take its money and return the account it was on."""
        name, amount = self._holds.get(number)
        self._check_allowed(name, by)  # before frozen
        # Cannot be insufficient: the money was set aside. No fee.
        self._change(name, -amount, kind)  # frozen, over_daily_limit
        self._holds.end(number)
        return name

    def holds(self, name):
        self._check_usable(name)
        return self._holds.of(name)

    def free_amount(self, name):
        """What `available` answers: unlike `history`, not for closed ones."""
        self._check_usable(name)
        return self.available(name)
