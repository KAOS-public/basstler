"""What the member file states, one class for each kind of statement.

`text()` is the statement as `print` shows it; `order(club)` is its place
among the statements of the same kind.
"""
from dataclasses import dataclass
from string import ascii_lowercase, ascii_uppercase

from club.values import format_amount

FOLD_CASE = str.maketrans(ascii_uppercase, ascii_lowercase)


@dataclass(frozen=True)
class Member:
    id: str
    name: str

    def text(self):
        return f'member {self.id} "{self.name}"'

    def order(self, club=None):
        return (self.name.translate(FOLD_CASE), self.id)


@dataclass(frozen=True)
class Group:
    id: str
    title: str

    def text(self):
        return f'group {self.id} "{self.title}"'

    def order(self, club=None):
        return self.id


@dataclass(frozen=True)
class Join:
    member: str
    group: str
    first: int | None = None
    last: int | None = None

    def covers(self, year):
        after_start = self.first is None or self.first <= year
        before_end = self.last is None or year <= self.last
        return after_start and before_end

    def text(self):
        words = ["join", self.member, self.group, self.first, self.last]
        return " ".join(str(word) for word in words if word is not None)

    def order(self, club):
        return (club.member_order(self.member), self.group)


@dataclass(frozen=True)
class Leader:
    member: str
    group: str

    def text(self):
        return f"leader {self.member} {self.group}"

    def order(self, club):
        return (club.member_order(self.member), self.group)


@dataclass(frozen=True)
class Fee:
    group: str
    year: int
    cents: int

    def text(self):
        return f"fee {self.group} {self.year} {format_amount(self.cents)}"

    def order(self, club):
        return (self.group, self.year)


@dataclass(frozen=True)
class Discount:
    member: str
    percent: int

    def text(self):
        return f"discount {self.member} {self.percent}"

    def order(self, club):
        return club.member_order(self.member)


@dataclass(frozen=True)
class Payment:
    member: str
    year: int
    cents: int

    def text(self):
        return f"paid {self.member} {self.year} {format_amount(self.cents)}"

    def order(self, club):
        return (club.member_order(self.member), self.year)
