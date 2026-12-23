"""Everything the program remembers."""

from dataclasses import dataclass, field
from itertools import count

BANK = "bank"


@dataclass(frozen=True)
class Entry:
    number: int
    day: int
    kind: str
    amount: int
    balance: int


@dataclass(eq=False)
class Account:
    """An account. Holds and payments point to it, so it can be renamed."""

    name: str
    is_bank: bool = False
    balance: int = 0
    history: list = field(default_factory=list)
    frozen: bool = False
    closed: bool = False
    limit: int = 0
    minimum: int = 0
    daily_limit: int | None = None
    owner: str | None = None

    @property
    def floor(self):
        """The lowest balance allowed. It does not bind the bank."""
        return self.minimum if self.minimum > 0 else -self.limit

    def left_on(self, day):
        """The money that left on the latest day or today, without fees."""
        total = 0
        for entry in reversed(self.history):
            if entry.day < day:
                break
            if entry.amount < 0 and entry.kind != "fee":
                total -= entry.amount
        return total


@dataclass(frozen=True)
class Hold:
    account: Account
    amount: int


@dataclass(frozen=True)
class Payment:
    number: int
    source: Account
    target: Account
    amount: int
    day: int


def name_order(account):
    """The sort key of every list of accounts."""
    return account.name.casefold(), account.name


class State:
    def __init__(self):
        self.accounts = {BANK: Account(BANK, is_bank=True)}
        self.holds = {}
        self.payments = {}
        self.fees = {"withdraw": 0, "transfer": 0}
        self.day = 1
        self.log = []  # the accepted commands that do not only read
        self.entry_numbers = count(1)
        self.hold_numbers = count(1)
        self.payment_numbers = count(1)

    @property
    def bank(self):
        # The bank cannot be renamed or closed.
        return self.accounts[BANK]

    def listed_accounts(self):
        """The accounts that belong in a list of accounts, in its order."""
        open_accounts = (a for a in self.accounts.values() if not a.closed)
        return sorted(open_accounts, key=name_order)

    def held(self, account):
        return sum(h.amount for h in self.holds.values() if h.account is account)

    def available(self, account):
        return account.balance - account.floor - self.held(account)
