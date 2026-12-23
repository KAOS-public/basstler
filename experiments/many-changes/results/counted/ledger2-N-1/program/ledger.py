"""The accounts: balances, their history, owners, credit and daily limits,
minimum balances, which are frozen or closed, and the day it is.

`change` is the only way to change a balance, so no change can go unrecorded.
"""

from dataclasses import dataclass, field

from fees import FEE_ENTRY


def leaves(amount, kind):
    """Whether a change is money leaving that counts for the daily limit."""
    return amount < 0 and kind != FEE_ENTRY


@dataclass
class Account:
    """All the ledger knows of one account, but for its name.

    Whatever is kept per account belongs here, so that `rename` takes it along.
    """

    balance: int = 0
    entries: list = field(default_factory=list)
    # How far below zero the balance may go.
    limit: int = 0
    # What must stay in the account; above 0, the credit limit does not count.
    minimum: int = 0
    # How much may leave the account in one day; None means any amount.
    daily_limit: int | None = None
    left_today: int = 0
    # The person who alone may dispose of the account; None means anyone may.
    owner: str | None = None
    frozen: bool = False
    closed: bool = False


class Ledger:
    def __init__(self):
        self._accounts = {}
        self._last_number = 0
        self._day = 1

    def __contains__(self, account):
        return account in self._accounts

    def names(self):
        """The names of all accounts that are not closed, in no promised order.

        `in` also finds closed accounts: their names stay taken.
        """
        return [name for name, account in self._accounts.items() if not account.closed]

    def open(self, account):
        self._accounts[account] = Account()

    def rename(self, account, new_name):
        """Give the account a name that is free; the old one becomes free."""
        self._accounts[new_name] = self._accounts.pop(account)

    def balance(self, account):
        return self._accounts[account].balance

    def limit(self, account):
        """How far below zero the balance may go."""
        return self._accounts[account].limit

    def set_limit(self, account, limit):
        self._accounts[account].limit = limit

    def minimum(self, account):
        """What must stay in the account."""
        return self._accounts[account].minimum

    def set_minimum(self, account, minimum):
        self._accounts[account].minimum = minimum

    def daily_limit(self, account):
        """How much may leave the account in one day; None means any amount."""
        return self._accounts[account].daily_limit

    def set_daily_limit(self, account, limit):
        self._accounts[account].daily_limit = limit

    def within_daily_limit(self, account, amount):
        """Whether this much more may leave the account today."""
        limit = self.daily_limit(account)
        return limit is None or self._accounts[account].left_today + amount <= limit

    def owner(self, account):
        """The person the account belongs to; None means it has no owner."""
        return self._accounts[account].owner

    def set_owner(self, account, owner):
        self._accounts[account].owner = owner

    def today(self):
        return self._day

    def next_day(self):
        """Go to the next day and return its number."""
        self._day += 1
        for account in self._accounts.values():
            account.left_today = 0
        return self._day

    def freeze(self, account):
        self._accounts[account].frozen = True

    def unfreeze(self, account):
        self._accounts[account].frozen = False

    def is_frozen(self, account):
        return self._accounts[account].frozen

    def close(self, account):
        """Close the account for good; its balance and history stay."""
        self._accounts[account].closed = True

    def is_closed(self, account):
        return self._accounts[account].closed

    def change(self, account, amount, kind):
        """Add `amount`, negative when money leaves, and record the entry.

        Cannot refuse: call it only after all checks of a command passed,
        that no money leaves a frozen account among them.
        With several accounts, change the one the money leaves first.
        """
        if amount == 0:
            return
        changed = self._accounts[account]
        if leaves(amount, kind):
            changed.left_today -= amount
        changed.balance += amount
        self._last_number += 1
        changed.entries.append(
            {
                "number": self._last_number,
                "kind": kind,
                "amount": amount,
                "balance": changed.balance,
                "day": self._day,
            }
        )

    def history(self, account):
        """Return the entries of the account, oldest first."""
        return [dict(entry) for entry in self._accounts[account].entries]
