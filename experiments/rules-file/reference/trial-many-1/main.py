"""Checker and printer for the text file of a club's members, groups and fees."""

from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field

STEP = int(os.environ.get("REFERENCE_STEP") or "24")
"""The requirement after which the program behaves."""

ANY_ORDER = STEP >= 12
NOTES_WITHDRAWN = STEP >= 15
MEMBERS_BY_NAME = STEP >= 16
FEES_STAY_VALID = STEP >= 18

ID_PATTERN = re.compile(r"[a-z][a-z0-9-]{0,19}")
YEAR_PATTERN = re.compile(r"(19|20)[0-9]{2}")
AMOUNT_PATTERN = re.compile(r"([0-9]{1,6})(?:\.([0-9]{2}))?")
PERCENTAGE_PATTERN = re.compile(r"[1-9][0-9]?|100")


# --------------------------------------------------------------- failures


class LineError(Exception):
    """One line of the file breaks a rule."""


class ArgumentError(Exception):
    """An argument is well placed but names nothing usable."""


class UsageError(Exception):
    """The program was started in a wrong way."""


# --------------------------------------------------------------- the club


@dataclass
class Member:
    """A person in the club."""

    id: str
    name: str
    line: int
    discount: int | None = None

    @property
    def order(self) -> tuple[str, str]:
        """The key by which members are ordered."""
        if not MEMBERS_BY_NAME:
            return ("", self.id)
        folded = "".join(c.lower() if "A" <= c <= "Z" else c for c in self.name)
        return (folded, self.id)


@dataclass
class Group:
    """A group that members can join."""

    id: str
    title: str
    line: int
    fees: dict[int, int] = field(default_factory=dict)
    """Cents by year."""
    leader: Member | None = None

    def fee_in(self, year: int) -> int:
        """The cents that count for the year."""
        if not FEES_STAY_VALID:
            return self.fees.get(year, 0)
        valid = [known for known in self.fees if known <= year]
        return self.fees[max(valid)] if valid else 0


@dataclass
class Join:
    """A member's place in a group."""

    member: Member
    group: Group
    years: list[int]
    """Nothing, the first year, or the first and the last year."""

    def covers(self, year: int) -> bool:
        """Whether the member owes the group's fee in the year."""
        if self.years and year < self.years[0]:
            return False
        return len(self.years) < 2 or year <= self.years[1]


@dataclass
class Payment:
    """Money received from a member for a year."""

    member: Member
    year: int
    cents: int


@dataclass
class Note:
    """A remark about a member or a group."""

    id: str
    text: str


@dataclass
class Club:
    """Everything the correct lines of a file say."""

    members: dict[str, Member] = field(default_factory=dict)
    groups: dict[str, Group] = field(default_factory=dict)
    joins: dict[tuple[str, str], Join] = field(default_factory=dict)
    payments: list[Payment] = field(default_factory=list)
    notes: list[Note] = field(default_factory=list)

    def sorted_members(self) -> list[Member]:
        """All members in listing order."""
        return sorted(self.members.values(), key=lambda member: member.order)

    def sorted_groups(self) -> list[Group]:
        """All groups in listing order."""
        return sorted(self.groups.values(), key=lambda group: group.id)

    def sorted_joins(self) -> list[Join]:
        """All joins by member, then group."""
        return sorted(
            self.joins.values(), key=lambda join: (join.member.order, join.group.id)
        )

    def sorted_payments(self) -> list[Payment]:
        """All payments by member, then year, then place in the file."""
        return sorted(
            self.payments, key=lambda payment: (payment.member.order, payment.year)
        )

    def owed(self, member: Member, year: int) -> int:
        """The cents a member owes for a year, discount included."""
        total = sum(
            join.group.fee_in(year)
            for join in self.joins.values()
            if join.member is member and join.covers(year)
        )
        return (total * (100 - (member.discount or 0)) + 50) // 100

    def paid(self, member: Member, year: int) -> int:
        """The cents a member has paid for a year."""
        return sum(
            payment.cents
            for payment in self.payments
            if payment.member is member and payment.year == year
        )

    def due(self, member: Member, year: int) -> int:
        """The cents a member still has to pay for a year."""
        return max(0, self.owed(member, year) - self.paid(member, year))


def money(cents: int) -> str:
    """An amount as it is printed."""
    return f"{cents // 100}.{cents % 100:02d}"


# --------------------------------------------------------------- reading lines


@dataclass(frozen=True)
class Word:
    """One word of a line."""

    text: str
    quoted: bool


def split_words(line: str) -> list[Word]:
    """The words of a line without its comment."""
    words: list[Word] = []
    position = 0
    separated = True
    while position < len(line):
        character = line[position]
        if character == "#":
            break
        if character == " ":
            separated = True
            position += 1
            continue
        if not separated:
            raise LineError("bad statement")
        separated = False
        if character == '"':
            end = line.find('"', position + 1)
            if end <= position + 1:
                raise LineError("bad statement")
            words.append(Word(line[position + 1 : end], True))
            position = end + 1
            continue
        end = position
        while end < len(line) and line[end] not in ' "#':
            end += 1
        words.append(Word(line[position:end], False))
        position = end
    return words


SHAPES = {
    "member": ["iq"],
    "group": ["iq"],
    "join": ["ii", "iiy", "iiyy"],
    "leader": ["ii"],
    "fee": ["iya"],
    "note": ["iq"],
    "discount": ["ip"],
    "paid": ["iya"],
}
"""Per statement the allowed words after the first; ``q`` is quoted text."""


@dataclass(frozen=True)
class Statement:
    """A line whose shape is correct."""

    line: int
    kind: str
    words: list[str]


def parse_statement(number: int, words: list[Word]) -> Statement:
    """The statement the words form."""
    first, *rest = words
    if first.quoted or first.text not in SHAPES:
        raise LineError("bad statement")
    if first.text == "note" and NOTES_WITHDRAWN:
        raise LineError("bad statement")
    if not any(
        [letter == "q" for letter in shape] == [word.quoted for word in rest]
        for shape in SHAPES[first.text]
    ):
        raise LineError("bad statement")
    return Statement(number, first.text, [word.text for word in rest])


def parse_id(text: str) -> str:
    """A well-formed id."""
    if not ID_PATTERN.fullmatch(text):
        raise LineError(f"bad id {text}")
    return text


def parse_year(text: str) -> int:
    """A valid year of the file."""
    if not YEAR_PATTERN.fullmatch(text):
        raise LineError(f"bad year {text}")
    return int(text)


def parse_amount(text: str) -> int:
    """An amount in cents."""
    match = AMOUNT_PATTERN.fullmatch(text)
    if not match:
        raise LineError(f"bad amount {text}")
    return int(match[1]) * 100 + int(match[2] or 0)


# --------------------------------------------------------------- building the club


class Reader:
    """Builds the club from a file and collects the errors."""

    PASSES = [
        {"member", "group"},
        {"join"},
        {"leader", "fee", "note", "discount", "paid"},
    ]
    """Statements of a pass rely only on those of the passes before."""

    def __init__(self, text: str) -> None:
        self.club = Club()
        self.errors: dict[int, str] = {}
        statements = self.read_statements(text)
        for kinds in self.PASSES:
            for statement in statements:
                if statement.kind in kinds:
                    self.apply(statement)

    def read_statements(self, text: str) -> list[Statement]:
        """All lines with a correct shape."""
        statements = []
        for number, line in enumerate(text.split("\n"), start=1):
            try:
                words = split_words(line)
                if words:
                    statements.append(parse_statement(number, words))
            except LineError as error:
                self.errors[number] = str(error)
        return statements

    def apply(self, statement: Statement) -> None:
        """Carry out a statement, or note its error."""
        handler = getattr(self, f"read_{statement.kind}")
        try:
            handler(statement.line, *statement.words)
        except LineError as error:
            self.errors[statement.line] = str(error)

    def error_lines(self) -> list[str]:
        """The errors as they are printed."""
        return [f"line {line}: {self.errors[line]}" for line in sorted(self.errors)]

    # lookups

    def find(self, things: dict, kind: str, line: int, text: str):
        """The declared thing a line refers to."""
        thing = things.get(parse_id(text))
        if thing is None or (not ANY_ORDER and thing.line >= line):
            raise LineError(f"unknown {kind} {text}")
        return thing

    def member(self, line: int, text: str) -> Member:
        """The member a line refers to."""
        return self.find(self.club.members, "member", line, text)

    def group(self, line: int, text: str) -> Group:
        """The group a line refers to."""
        return self.find(self.club.groups, "group", line, text)

    def new_id(self, text: str) -> str:
        """A well-formed id that nothing has yet."""
        parse_id(text)
        owner = self.club.members.get(text) or self.club.groups.get(text)
        if owner:
            raise LineError(f"id {text} already used in line {owner.line}")
        return text

    # statements

    def read_member(self, line: int, id_text: str, name: str) -> None:
        """Declare a member."""
        identifier = self.new_id(id_text)
        self.club.members[identifier] = Member(identifier, name, line)

    def read_group(self, line: int, id_text: str, title: str) -> None:
        """Declare a group."""
        identifier = self.new_id(id_text)
        self.club.groups[identifier] = Group(identifier, title, line)

    def read_join(
        self, line: int, member_text: str, group_text: str, *year_texts: str
    ) -> None:
        """Put a member into a group."""
        member = self.member(line, member_text)
        group = self.group(line, group_text)
        years = [parse_year(text) for text in year_texts]
        if len(years) == 2 and years[1] < years[0]:
            raise LineError(f"bad period {years[0]} {years[1]}")
        key = (member.id, group.id)
        if key in self.club.joins:
            raise LineError(f"{member.id} is already in {group.id}")
        self.club.joins[key] = Join(member, group, years)

    def read_leader(self, line: int, member_text: str, group_text: str) -> None:
        """Make a member the leader of a group."""
        member = self.member(line, member_text)
        group = self.group(line, group_text)
        if (member.id, group.id) not in self.club.joins:
            raise LineError(f"{member.id} is not in {group.id}")
        if group.leader:
            raise LineError(f"leader of {group.id} already set")
        group.leader = member

    def read_fee(
        self, line: int, group_text: str, year_text: str, amount_text: str
    ) -> None:
        """Set a group's fee for a year."""
        group = self.group(line, group_text)
        year = parse_year(year_text)
        cents = parse_amount(amount_text)
        if year in group.fees:
            raise LineError(f"fee for {group.id} {year} already set")
        group.fees[year] = cents

    def read_note(self, line: int, id_text: str, text: str) -> None:
        """Attach a remark to a member or a group."""
        things = {**self.club.members, **self.club.groups}
        self.club.notes.append(Note(self.find(things, "id", line, id_text).id, text))

    def read_discount(self, line: int, member_text: str, percent_text: str) -> None:
        """Give a member a discount."""
        member = self.member(line, member_text)
        if not PERCENTAGE_PATTERN.fullmatch(percent_text):
            raise LineError(f"bad percentage {percent_text}")
        if member.discount is not None:
            raise LineError(f"discount for {member.id} already set")
        member.discount = int(percent_text)

    def read_paid(
        self, line: int, member_text: str, year_text: str, amount_text: str
    ) -> None:
        """Record a payment."""
        member = self.member(line, member_text)
        year = parse_year(year_text)
        self.club.payments.append(Payment(member, year, parse_amount(amount_text)))


# --------------------------------------------------------------- command line


@dataclass
class Invocation:
    """The arguments of a correct start."""

    command: str
    argument: str
    """The command's only argument, empty where it takes none."""
    csv: bool = False
    force: bool = False
    group: str | None = None


ARGUMENT_COUNTS = {
    "check": 0,
    "print": 0,
    "roster": 1,
    "groups": 0,
    "bill": 1,
    "due": 1,
    "show": 1,
    "years": 0,
}


def allowed_options(command: str) -> set[str]:
    """The options meant for a command."""
    if command == "check":
        return set()
    if command == "print":
        return {"--force"}
    if command in ("bill", "due"):
        return {"--force", "--csv", "--group"}
    return {"--force", "--csv"}


def parse_arguments(arguments: list[str]) -> Invocation:
    """What the user asks for."""
    plain: list[str] = []
    options: dict[str, str] = {}
    remaining = iter(arguments)
    for argument in remaining:
        if not argument.startswith("--"):
            plain.append(argument)
            continue
        if argument in options:
            raise UsageError
        options[argument] = ""
        if argument == "--group":
            value = next(remaining, None)
            if value is None or value.startswith("--"):
                raise UsageError
            options[argument] = value
    if not plain or ARGUMENT_COUNTS.get(plain[0]) != len(plain) - 1:
        raise UsageError
    if not set(options) <= allowed_options(plain[0]):
        raise UsageError
    return Invocation(
        command=plain[0],
        argument="".join(plain[1:]),
        csv="--csv" in options,
        force="--force" in options,
        group=options.get("--group"),
    )


# --------------------------------------------------------------- commands


class Report:
    """Answers one command about a club."""

    def __init__(self, club: Club, invocation: Invocation) -> None:
        self.club = club
        self.invocation = invocation

    def lines(self) -> list[str]:
        """The output lines of the command."""
        command = self.invocation.command
        if command == "check":
            return ["ok"]
        if command == "print":
            return self.statements() or ["none"]
        rows = getattr(self, f"{command}_rows")()
        return [self.join_fields(row) for row in rows] or ["none"]

    def join_fields(self, fields: list[str]) -> str:
        """One line of results."""
        if not self.invocation.csv:
            return " | ".join(fields)
        return ",".join(f'"{text}"' if "," in text else text for text in fields)

    def statements(self) -> list[str]:
        """The whole file in its tidy form."""
        club = self.club
        members = club.sorted_members()
        groups = club.sorted_groups()
        joins = club.sorted_joins()
        lines = [f'member {member.id} "{member.name}"' for member in members]
        lines += [f'group {group.id} "{group.title}"' for group in groups]
        for join in joins:
            words = ["join", join.member.id, join.group.id, *map(str, join.years)]
            lines.append(" ".join(words))
        lines += [
            f"leader {join.member.id} {join.group.id}"
            for join in joins
            if join.group.leader is join.member
        ]
        lines += [
            f"fee {group.id} {year} {money(group.fees[year])}"
            for group in groups
            for year in sorted(group.fees)
        ]
        lines += [
            f'note {note.id} "{note.text}"'
            for note in sorted(club.notes, key=lambda note: note.id)
        ]
        lines += [
            f"discount {member.id} {member.discount}"
            for member in members
            if member.discount is not None
        ]
        lines += [
            f"paid {payment.member.id} {payment.year} {money(payment.cents)}"
            for payment in club.sorted_payments()
        ]
        return lines

    # arguments

    def named_group(self, text: str) -> Group:
        """The group an argument names."""
        if text not in self.club.groups:
            raise ArgumentError(f"unknown group {text}")
        return self.club.groups[text]

    def year(self) -> int:
        """The year the argument gives."""
        text = self.invocation.argument
        if not YEAR_PATTERN.fullmatch(text):
            raise ArgumentError(f"bad year {text}")
        return int(text)

    # tables

    def roster_rows(self) -> list[list[str]]:
        """The members of a group, its leader first."""
        group = self.named_group(self.invocation.argument)
        rows = []
        for member in self.club.sorted_members():
            if (member.id, group.id) not in self.club.joins:
                continue
            if member is group.leader:
                rows.insert(0, [member.id, member.name, "leader"])
            else:
                rows.append([member.id, member.name])
        return rows

    def groups_rows(self) -> list[list[str]]:
        """All groups with their sizes."""
        sizes = dict.fromkeys(self.club.groups, 0)
        for _, group_id in self.club.joins:
            sizes[group_id] += 1
        return [
            [group.id, group.title, str(sizes[group.id])]
            for group in self.club.sorted_groups()
        ]

    def bill_rows(self) -> list[list[str]]:
        """What members owe for a year."""
        return self.amount_rows(self.club.owed)

    def due_rows(self) -> list[list[str]]:
        """What members still have to pay for a year."""
        return self.amount_rows(self.club.due)

    def amount_rows(self, amount_of) -> list[list[str]]:
        """Members with an amount above zero, and the total."""
        year = self.year()
        members = self.club.sorted_members()
        if self.invocation.group is not None:
            group = self.named_group(self.invocation.group)
            members = [
                member
                for member in members
                if (member.id, group.id) in self.club.joins
            ]
        rows = []
        total = 0
        for member in members:
            cents = amount_of(member, year)
            if cents > 0:
                rows.append([member.id, member.name, money(cents)])
                total += cents
        if rows:
            rows.append(["total", money(total)])
        return rows

    def show_rows(self) -> list[list[str]]:
        """Everything about one member."""
        member = self.club.members.get(self.invocation.argument)
        if member is None:
            raise ArgumentError(f"unknown member {self.invocation.argument}")
        rows = [["member", member.id, member.name]]
        if member.discount is not None:
            rows.append(["discount", str(member.discount)])
        rows += [
            ["group", join.group.id, join.group.title]
            for join in self.club.sorted_joins()
            if join.member is member
        ]
        rows += [
            ["paid", str(payment.year), money(payment.cents)]
            for payment in self.club.sorted_payments()
            if payment.member is member
        ]
        return rows

    def years_rows(self) -> list[list[str]]:
        """Sums per year."""
        club = self.club
        years = {payment.year for payment in club.payments}
        for group in club.groups.values():
            years.update(group.fees)
        return [
            [
                str(year),
                *(
                    money(sum(amount_of(member, year) for member in club.members.values()))
                    for amount_of in (club.owed, club.paid, club.due)
                ),
            ]
            for year in sorted(years)
        ]


def run(arguments: list[str], text: str) -> tuple[int, list[str]]:
    """The exit code and the output lines of one start."""
    try:
        invocation = parse_arguments(arguments)
    except UsageError:
        return 2, ["usage: main.py <command>"]
    reader = Reader(text)
    errors = reader.error_lines()
    if errors and not invocation.force:
        return 1, errors
    try:
        results = Report(reader.club, invocation).lines()
    except ArgumentError as error:
        return 1, [*errors, str(error)]
    return (1 if errors else 0), errors + results


def main() -> None:
    """Answer one start of the program."""
    text = sys.stdin.buffer.read().decode("utf-8")
    code, lines = run(sys.argv[1:], text)
    sys.stdout.buffer.write(("\n".join(lines) + "\n").encode("utf-8"))
    sys.exit(code)


if __name__ == "__main__":
    main()
