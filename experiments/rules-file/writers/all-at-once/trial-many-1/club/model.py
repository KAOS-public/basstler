"""The club as the correct lines of the member file describe it."""
from club.errors import LineError
from club.records import Discount, Fee, Group, Join, Leader, Member, Payment


class Club:
    def __init__(self):
        self.declared_in = {}  # id -> line of its declaration
        self.members = {}  # id -> Member
        self.groups = {}  # id -> Group
        self.joins = {}  # (member, group) -> Join
        self.leaders = {}  # group -> Leader
        self.fees = {}  # (group, year) -> Fee
        self.discounts = {}  # member -> Discount
        self.payments = []

    def add_member(self, line, ident, name):
        self._declare(line, ident)
        self.members[ident] = Member(ident, name)

    def add_group(self, line, ident, title):
        self._declare(line, ident)
        self.groups[ident] = Group(ident, title)

    def _declare(self, line, ident):
        if ident in self.declared_in:
            first = self.declared_in[ident]
            raise LineError(f"id {ident} already used in line {first}")
        self.declared_in[ident] = line

    def add_join(self, line, member, group, first=None, last=None):
        if last is not None and last < first:
            raise LineError(f"bad period {first} {last}")
        if (member, group) in self.joins:
            raise LineError(f"{member} is already in {group}")
        self.joins[member, group] = Join(member, group, first, last)

    def add_leader(self, line, member, group):
        if (member, group) not in self.joins:
            raise LineError(f"{member} is not in {group}")
        if group in self.leaders:
            raise LineError(f"leader of {group} already set")
        self.leaders[group] = Leader(member, group)

    def add_fee(self, line, group, year, cents):
        if (group, year) in self.fees:
            raise LineError(f"fee for {group} {year} already set")
        self.fees[group, year] = Fee(group, year, cents)

    def add_discount(self, line, member, percent):
        if member in self.discounts:
            raise LineError(f"discount for {member} already set")
        self.discounts[member] = Discount(member, percent)

    def add_payment(self, line, member, year, cents):
        self.payments.append(Payment(member, year, cents))

    def member_order(self, ident):
        return self.members[ident].order()

    def ordered(self, records):
        """The records in the order of all lists; equal ones keep theirs."""
        return sorted(records, key=lambda record: record.order(self))

    def members_of(self, group):
        """The members of a group, in order."""
        return self.ordered(
            self.members[join.member]
            for join in self.joins.values()
            if join.group == group
        )

    def groups_of(self, member):
        """The groups a member is in, in order."""
        return self.ordered(
            self.groups[join.group]
            for join in self.joins.values()
            if join.member == member
        )
