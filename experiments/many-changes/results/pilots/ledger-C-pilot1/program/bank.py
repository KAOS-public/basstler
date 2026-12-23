"""The accounts and what can be done with them. All money is in whole cents."""

from holds import Holds


BANK = "bank"
"""The account that is always there, receives the fees and has enough money for anything."""

FEE_KINDS = ("withdraw", "transfer")
"""The commands that a fee can be set for."""


def name_order(account):
    """The sort key of every list of accounts: by name regardless of case, then by the name as it is."""
    # str(): nothing requires a name to be text, and a list must not fail on one that is not
    name = str(account)
    return name.casefold(), name


def _interest(balance, rate):
    """Balance times rate, which is in hundredths of a percent, to the nearest cent; half a cent goes to the even one."""
    cents, rest = divmod(balance * rate, 10_000)
    # in integers, so that large balances stay exact
    round_up = 2 * rest > 10_000 or (2 * rest == 10_000 and cents % 2 == 1)
    return cents + round_up


class Refused(Exception):
    """A command that cannot be carried out; its text is the error code.

    `at` is the position, in a batch, of the command that was refused; otherwise it is None.
    """

    def __init__(self, code, at=None):
        super().__init__(code)
        self.at = at


class Bank:
    """Balances may only be changed through `_post`, which refuses what is not allowed and writes the history.

    A command hands `_post` all its changes in one call, so that it is carried out as a whole or not at all.
    Whether an account has enough money is decided by `_covers` alone, which counts the holds as already gone.
    """

    def __init__(self):
        self._balances = {}
        self._histories = {}
        self._limits = {}
        self._holds = Holds()
        self._frozen = set()
        self._closed = set()
        self._entry_count = 0
        self._audit_log = []
        self._fees = dict.fromkeys(FEE_KINDS, 0)
        self.open(BANK)

    def open(self, account):
        if account in self._balances:
            raise Refused("exists")
        self._balances[account] = 0
        self._histories[account] = []
        self._limits[account] = 0

    def balance(self, account):
        if account not in self._balances:
            raise Refused("unknown_account")
        return self._balances[account]

    def accounts(self):
        """All accounts that are not closed, with their balances, sorted by name."""
        listed = sorted(self._balances.keys() - self._closed, key=name_order)
        return [(account, self._balances[account]) for account in listed]

    def total(self):
        return sum(self._balances.values())

    def transfer(self, source, target, amount, kind):
        # both accounts are looked up first: unknown_account outranks the other refusals
        self.balance(source)
        self.balance(target)
        if source == target:
            raise Refused("same_account")
        self._usable_balance(source)
        self._usable_balance(target)
        # the source comes first: its entry gets the lower number
        self._post((source, -amount, kind), (target, amount, kind), *self._fee_changes(kind, source))

    def deposit(self, account, amount, kind):
        self._usable_balance(account)
        self._post((account, amount, kind))
        return self._balances[account]

    def withdraw(self, account, amount, kind):
        self._usable_balance(account)
        self._post((account, -amount, kind), *self._fee_changes(kind, account))
        return self._balances[account]

    def pay_interest(self, rate, kind):
        """Pays each account its interest out of `bank` and returns the sum of it all."""
        due = [(account, _interest(balance, rate), kind) for account, balance in self._earning_accounts()]
        paid = sum(amount for _, amount, _ in due)
        # the bank comes first: its entry gets the lower number
        self._post((BANK, -paid, kind), *due)
        return paid

    def set_limit(self, account, limit):
        if not self._covers(account, self._usable_balance(account), limit):
            raise Refused("insufficient")
        self._limits[account] = limit

    def hold(self, account, amount):
        if not self._covers(account, self._usable_balance(account) - amount, self._limits[account]):
            raise Refused("insufficient")
        return self._holds.add(account, amount)

    def release(self, number):
        self._find_hold(number)  # refuses an unknown or ended hold
        self._holds.end(number)

    def capture(self, number, kind):
        account, amount = self._find_hold(number)
        self._post((account, -amount, kind), ending=number)
        self._holds.end(number)

    def available(self, account):
        return self._usable_balance(account) + self._limits[account] - self._holds.held(account)

    def set_fee(self, kind, fee):
        self._fees[kind] = fee

    def freeze(self, account):
        self._usable_balance(account)  # refuses an unknown or closed account
        self._frozen.add(account)

    def unfreeze(self, account):
        self._usable_balance(account)  # refuses an unknown or closed account
        self._frozen.discard(account)

    def close(self, account):
        self.balance(account)  # unknown_account outranks reserved
        if account == BANK:
            raise Refused("reserved")
        if self._usable_balance(account) != 0 or self._holds.held(account):
            raise Refused("not_empty")
        self._closed.add(account)

    def history(self, account):
        self.balance(account)  # refuses an unknown account
        return list(self._histories[account])

    def note_command(self, name):
        self._audit_log.append(name)

    def audit(self):
        return list(self._audit_log)

    def _earning_accounts(self):
        """The accounts that interest is paid to, with their balances, in the order of lists of accounts."""
        return [(account, balance) for account, balance in self.accounts()
                if account != BANK and balance > 0 and account not in self._frozen]

    def _usable_balance(self, account):
        """The balance of an account that a command wants to work on; only reading is possible once it is closed."""
        balance = self.balance(account)
        if account in self._closed:
            raise Refused("closed")
        return balance

    def _find_hold(self, number):
        hold = self._holds.find(number)
        if hold is None:
            raise Refused("unknown_hold")
        return hold

    def _fee_changes(self, kind, payer):
        """The changes that charge the fee of this kind to the account the money leaves."""
        if payer == BANK:
            return []
        fee = self._fees[kind]
        return [(payer, -fee, "fee"), (BANK, fee, "fee")]

    def _post(self, *changes, ending=None):
        """Carries out changes of (account, amount, kind), each for an existing account, in the order given.

        `ending` numbers a hold that these changes use up, so that its money does not count as gone.
        """
        changes = [change for change in changes if change[1] != 0]
        totals = self._totals(changes)
        # all accounts are checked before the first is changed; frozen outranks insufficient
        if any(account in self._frozen for account in totals):
            raise Refused("frozen")
        if not all(self._covers(account, self._balances[account] + total, self._limits[account], ending)
                   for account, total in totals.items()):
            raise Refused("insufficient")
        for account, amount, kind in changes:
            self._record(account, amount, kind)

    @staticmethod
    def _totals(changes):
        """What the changes add up to for each account they concern."""
        totals = {}
        for account, amount, _ in changes:
            totals[account] = totals.get(account, 0) + amount
        return totals

    def _covers(self, account, balance, limit, ending=None):
        """Whether the account, having this limit, may have this balance beside its holds (without `ending`)."""
        return account == BANK or balance - self._holds.held(account, ending) >= -limit

    def _record(self, account, amount, kind):
        self._balances[account] += amount
        self._entry_count += 1
        entry = {"number": self._entry_count, "kind": kind, "amount": amount, "balance": self._balances[account]}
        self._histories[account].append(entry)
