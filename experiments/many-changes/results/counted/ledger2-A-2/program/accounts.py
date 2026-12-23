"""The accounts, their balances and the audit list, kept in memory.

Balances change only through Accounts._change, which also writes the history
and refuses to take money out of a frozen account; money can still reach it. A
command that changes several accounts has to check all of them before its first
change. Only a batch relies on Accounts.restart instead, to take back the
commands before a refused one.

Money on hold is still part of the balance but cannot be used for anything else.
Whatever decides whether an account has enough money starts from
Accounts._not_held, not from the balance. An account with a hold cannot be
closed.

An account can have a minimum that must stay in it. While it is above 0, it
takes the place of the credit limit in Accounts._covered. Such an account always
holds at least its minimum, so it is never empty enough to be closed.

All money leaving an account, except fees, counts towards its daily limit.
Accounts._change sees to that for every command. A command that changes several
accounts, or that can be refused as "insufficient", has to ask for the daily
limit before that.

An account can have an owner, and then only the owner may take money out of it,
set its money aside or change anything about it. A command that does any of this
asks with Accounts._require_own instead of _require_open, or with
Owners.require where it has found the account through a hold or a payment. It
asks directly after "closed" and before every later error. Money leaving is
also checked by Accounts._change, for every command. Putting money in and
reading ask nothing. Commands about the whole program and planned payments ask
nothing either: they do their work inside Owners.not_asked.

The account BANK exists from the start, has no limit on how far it may go below
zero, receives the fees and pays the interest.

A closed account keeps its name, its balance of zero and its history, and is
left out of Accounts.names. Only reading its balance and history may still name
it: they use _require_known, every other command uses _require_open, directly or
through _require_own. Whatever is planned for a later time with an account, on
either side, has to end without happening when the account is closed.

An account is known by its name in everything kept here, in Days, Holds, Owners
and Payments. Accounts.rename has to move all of it, so that nothing is left under
the old name. The audit list keeps the commands as they were given, because
carried out in order they rename the account at the same point again.

Planned payments are carried out by Accounts.next_day through
Accounts.transfer, so whatever judges a transfer judges them too. They are not
on the audit list: carrying out "next_day" again runs them again.

Everything an Accounts holds follows from the accepted commands on its audit
list, given in order to a new one. Undo and refused batches rely on this: state
must not depend on anything else, such as the clock or chance.
"""

import copy
import itertools

from checks import FEE_KINDS, Refused
from days import Days
from holds import Hold, Holds
from owners import Owners
from payments import Payment, Payments
from renaming import move_key
from summary import day_figures

BANK = "bank"
# The kind of the entries of a fee.
FEE = "fee"
# The kind of the entries of a transfer, planned or not.
TRANSFER = "transfer"
# Rates are in hundredths of a percent, so this rate is the whole amount.
WHOLE_RATE = 10_000


def _part(cents, rate):
    """Return the rate's part of an amount in whole cents, rounded down."""
    return cents * rate // WHOLE_RATE


def _list_position(name):
    """Return the sort key of a name in a list of accounts."""
    return (name != BANK, name.casefold(), name)


class Accounts:
    def __init__(self):
        self._balances = {}
        self._entries = {}
        # How far below zero each balance may go.
        self._limits = {}
        # What must stay in each account; 0 for no minimum.
        self._minimums = {}
        self._frozen = set()
        self._closed = set()
        self._holds = Holds()
        self._days = Days()
        self._owners = Owners()
        self._payments = Payments()
        # The accepted commands that do more than read, oldest first.
        self._accepted = []
        # One sequence for the entries of all accounts together.
        self._numbers = itertools.count(1)
        self._rates = dict.fromkeys(FEE_KINDS, 0)
        self.open(BANK)

    def given_by(self, person):
        """Note who gives the command that is carried out next."""
        self._owners.giver = person

    def note_command(self, command):
        """Put an accepted command on the audit list."""
        # A deep copy, because a batch carries its commands in a list.
        self._accepted.append(copy.deepcopy(command))

    def audit(self):
        """Return the names on the audit list, oldest first."""
        return [command["do"] for command in self._accepted]

    def restart(self):
        """Go back to the start and return the audit list as it was.

        Carrying out these commands again, in this order, restores everything.
        """
        accepted = self._accepted
        self.__init__()
        return accepted

    def rewind(self):
        """Go back to the start and return what leads to before the last command.

        These are all accepted commands but the last, which have to be carried
        out again in this order.
        """
        if not self._accepted:
            raise Refused("nothing_to_undo")
        return self.restart()[:-1]

    def open(self, name):
        self._require_free(name)
        self._balances[name] = 0
        self._entries[name] = []
        self._limits[name] = 0
        self._minimums[name] = 0

    def close(self, name):
        # BANK always exists and is never closed, so this can be judged first.
        if name == BANK:
            raise Refused("reserved")
        self._require_own(name)
        # Closing also ends the payments that others have planned to it.
        for source in self._payments.sources_to(name):
            self._owners.require(source)
        if self._balances[name] != 0 or self._holds.of(name):
            raise Refused("not_empty")
        self._payments.end_all_with(name)
        self._closed.add(name)

    def rename(self, old, new):
        """Give an open account a name that no account has."""
        # BANK always exists and keeps its name, so this can be judged first.
        if old == BANK:
            raise Refused("reserved")
        self._require_own(old)
        self._require_free(new)
        by_names = (self._balances, self._entries, self._limits, self._minimums)
        for by_name in by_names:
            move_key(by_name, old, new)
        if old in self._frozen:
            self._frozen.remove(old)
            self._frozen.add(new)
        # A closed account is never renamed, so _closed cannot hold the name.
        self._holds.rename(old, new)
        self._days.rename(old, new)
        self._owners.rename(old, new)
        self._payments.rename(old, new)

    def balance(self, name):
        self._require_known(name)
        return self._balances[name]

    def names(self):
        """Return the names of the open accounts, in the order of every list.

        BANK stands first. For the others, upper and lower case do not matter, except between names that differ in
        nothing else.
        """
        still_open = self._balances.keys() - self._closed
        return sorted(still_open, key=_list_position)

    def total(self):
        """Return the sum of all balances."""
        return sum(self._balances.values())

    def freeze(self, name):
        self._require_own(name)
        self._frozen.add(name)

    def unfreeze(self, name):
        self._require_own(name)
        self._frozen.discard(name)

    def available(self, name):
        """Return how much money can still be taken out of the account today.

        None stands for no bound, which only BANK has.
        """
        self._require_open(name)
        if name == BANK:
            return None
        rest = self._days.rest(name)
        covered = self._covered(name)
        return covered if rest is None else min(covered, rest)

    def hold(self, name, cents):
        """Set money aside and return the number of the new hold."""
        self._require_own(name)
        # No balance changes, so money of a frozen account can be put on hold.
        self._require_available(name, cents)
        return self._holds.add(Hold(name, cents))

    def release(self, number):
        """End a hold, so that its money can be used again."""
        hold = self._holds.find(number)
        self._owners.require(hold.account)
        self._holds.end(number)

    def capture(self, number, kind):
        """End a hold and take its money out of the account, without a fee."""
        hold = self._holds.find(number)
        # The money was set aside, so only the owner or a freeze can stop this.
        self._change(hold.account, -hold.amount, kind)
        self._holds.end(number)

    def holds(self, name):
        """Return number and amount of the account's holds, newest first."""
        self._require_open(name)
        return self._holds.of(name)

    def set_limit(self, name, limit):
        """Set the credit limit of the account and return the one it had."""
        self._require_own(name)
        # No balance changes, so a frozen account can be given a new limit.
        # BANK may be below any limit, because its limit never applies.
        if name != BANK and self._not_held(name) < -limit:
            raise Refused("insufficient")
        before = self._limits[name]
        self._limits[name] = limit
        return before

    def set_minimum(self, name, cents):
        """Set the minimum of the account and return the one it had."""
        # BANK always exists, so this can be judged first.
        if name == BANK:
            raise Refused("reserved")
        self._require_own(name)
        # No balance changes, so a frozen account can be given a new minimum.
        # A minimum of 0 asks for nothing, even from a balance below zero.
        if cents and self._not_held(name) < cents:
            raise Refused("insufficient")
        before = self._minimums[name]
        self._minimums[name] = cents
        return before

    def set_daily_limit(self, name, cents):
        """Set the daily limit of the account and return the one it had."""
        # BANK always exists, so this can be judged first.
        if name == BANK:
            raise Refused("reserved")
        self._require_own(name)
        return self._days.set_limit(name, cents)

    def set_owner(self, name, owner):
        """Set the owner of the account and return the one it had."""
        self._require_own(name)
        return self._owners.set(name, owner)

    def schedule(self, source, target, cents, day):
        """Plan a transfer and return the number of the new payment."""
        # "bad_day" comes before anything about the accounts.
        self._days.require_later(day)
        self._require_parties(source, [target])
        return self._payments.add(Payment(source, target, cents, day))

    def cancel_payment(self, number):
        payment = self._payments.find(number)
        self._owners.require(payment.source)
        self._payments.end(number)

    def payments(self):
        """Return number and payment of those still to come, newest first."""
        return self._payments.newest_first()

    def next_day(self):
        """Go to the next day and run its payments.

        Return the number of the day, and number and error code of each refused
        payment in the order in which they were tried.
        """
        today = self._days.next()
        # The payments were allowed when they were planned.
        with self._owners.not_asked():
            return today, self._run_payments(today)

    def _run_payments(self, day):
        failed = []
        for number, payment in self._payments.take_due(day):
            try:
                self.transfer(
                    payment.source, payment.target, payment.amount, TRANSFER
                )
            except Refused as refusal:
                failed.append((number, refusal.code))
        return failed

    def set_fee(self, kind, rate):
        """Set the fee rate of a kind of command and return the one it had."""
        before = self._rates[kind]
        self._rates[kind] = rate
        return before

    def history(self, name):
        """Return the entries of the account, oldest first."""
        self._require_known(name)
        return list(self._entries[name])

    def summary(self, day):
        """Return name and figures of the day for every account in names()."""
        self._days.require_begun(day)
        return [
            (name, day_figures(self._entries[name], day, FEE))
            for name in self.names()
        ]

    def deposit(self, name, cents, kind):
        self._require_open(name)
        return self._change(name, cents, kind)

    def withdraw(self, name, cents, kind):
        self._require_own(name)
        fee = self._fee(name, cents, kind)
        self._require_takeable(name, cents, fee)
        self._change(name, -cents, kind)
        self._charge(name, fee)
        return self._balances[name]

    def transfer(self, source, target, cents, kind):
        self.split(source, [(target, cents)], kind)

    def split(self, source, portions, kind):
        """Move money from one account to others, at the fee of one transfer.

        portions holds the receiving accounts and the cents each of them gets.
        """
        self._require_parties(source, [target for target, _ in portions])
        total = sum(cents for _, cents in portions)
        fee = self._fee(source, total, TRANSFER)
        self._require_takeable(source, total, fee)
        # The account the money leaves gets its entry first.
        self._change(source, -total, kind)
        for target, cents in portions:
            self._change(target, cents, kind)
        self._charge(source, fee)

    def pay_interest(self, rate, kind):
        """Pay interest out of BANK and return the sum of it."""
        due = {
            name: _part(self._balances[name], rate)
            for name in self.names()
            if self._earns_interest(name)
        }
        paid = sum(due.values())
        # BANK comes first: if it is frozen, nothing has been changed yet.
        # Interest is about the whole program, so BANK's owner is not asked.
        with self._owners.not_asked():
            self._change(BANK, -paid, kind)
        for name, cents in due.items():
            self._change(name, cents, kind)
        return paid

    def _earns_interest(self, name):
        return name != BANK and self._balances[name] > 0

    def _require_free(self, name):
        """Refuse a name that an account has, open or closed."""
        if name in self._balances:
            raise Refused("exists")

    def _require_known(self, name):
        if name not in self._balances:
            raise Refused("unknown_account")

    def _require_open(self, name):
        """Refuse an account that does not exist or has been closed."""
        self._require_known(name)
        if name in self._closed:
            raise Refused("closed")

    def _require_own(self, name):
        """Refuse unless the account is open and its owner, if any, asks."""
        self._require_open(name)
        self._owners.require(name)

    def _require_parties(self, source, targets):
        """Refuse unless money could go from the account to all the others."""
        names = [source, *targets]
        # All accounts must be known before anything else is judged or moved.
        for name in names:
            self._require_known(name)
        if len(set(names)) != len(names):
            raise Refused("same_account")
        for name in names:
            self._require_open(name)
        self._owners.require(source)

    def _fee(self, payer, cents, kind):
        """Return the fee in whole cents."""
        if payer == BANK:
            return 0
        return _part(cents, self._rates.get(kind, 0))

    def _require_takeable(self, name, cents, fee):
        """Refuse unless cents and the fee can both leave the account."""
        # Checked before any change, and "frozen" before "insufficient".
        self._require_unfrozen(name)
        # "over_daily_limit" comes before "insufficient", and fees do not count.
        self._days.require_within(name, cents)
        self._require_available(name, cents + fee)

    def _require_available(self, name, cents):
        """Refuse unless the account has cents that are free to be used."""
        if name != BANK and cents > self._covered(name):
            raise Refused("insufficient")

    def _covered(self, name):
        """Return how much of the money not on hold may be used.

        That is all above the minimum or, without one, all down to the credit
        limit below zero.
        """
        floor = self._minimums[name] or -self._limits[name]
        return self._not_held(name) - floor

    def _not_held(self, name):
        """Return the balance without the money on hold."""
        return self._balances[name] - self._holds.total(name)

    def _charge(self, payer, fee):
        """Move the fee to BANK; the payer's entry comes first."""
        self._change(payer, -fee, FEE)
        self._change(BANK, fee, FEE)

    def _require_unfrozen(self, name):
        """Refuse to take money out of a frozen account."""
        if name in self._frozen:
            raise Refused("frozen")

    def _change(self, name, cents, kind):
        """Add cents, negative when money leaves, and record the change."""
        self._require_open(name)
        if cents < 0:
            self._take_out(name, -cents, kind)
        self._balances[name] += cents
        if cents:
            self._record(name, cents, kind)
        return self._balances[name]

    def _take_out(self, name, cents, kind):
        """Refuse or count money leaving, before the balance changes."""
        self._owners.require(name)
        self._require_unfrozen(name)
        if kind != FEE:
            self._days.require_within(name, cents)
            self._days.count(name, cents)

    def _record(self, name, cents, kind):
        entry = {
            "number": next(self._numbers),
            "kind": kind,
            "amount": cents,
            "balance": self._balances[name],
            "day": self._days.today,
        }
        self._entries[name].append(entry)
