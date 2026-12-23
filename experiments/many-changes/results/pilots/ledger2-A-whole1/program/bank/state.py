"""Everything the program remembers."""
from dataclasses import dataclass, field

from .errors import require

BANK = "bank"


@dataclass(eq=False)
class Account:
    """One account. Others refer to the object, so it can be renamed."""

    name: str
    balance: int = 0
    limit: int = 0
    minimum: int = 0
    daily_limit: int | None = None
    owner: str | None = None
    frozen: bool = False
    closed: bool = False
    entries: list = field(default_factory=list)

    @property
    def is_bank(self):
        return self.name == BANK


@dataclass(frozen=True)
class Entry:
    number: int
    kind: str
    amount: int
    balance: int
    day: int


@dataclass(frozen=True)
class Hold:
    account: Account
    amount: int


@dataclass(frozen=True)
class Payment:
    sender: Account
    receiver: Account
    amount: int
    day: int


def _list_order(account):
    return (not account.is_bank, account.name.casefold(), account.name)


class State:
    def __init__(self):
        self.accounts = {BANK: Account(BANK)}
        self.holds = {}  # number -> Hold, only those not ended
        self.payments = {}  # number -> Payment, only those still to come
        self.fees = {"withdraw": 0, "transfer": 0}
        self.day = 1
        self.last_entry = 0
        self.last_hold = 0
        self.last_payment = 0
        self.log = []  # accepted commands that do not only read

    @property
    def bank(self):
        return self.accounts[BANK]

    def find(self, name):
        require(name in self.accounts, "unknown_account")
        return self.accounts[name]

    def listed(self):
        """The accounts of any list of accounts, in its order."""
        still_open = (a for a in self.accounts.values() if not a.closed)
        return sorted(still_open, key=_list_order)
