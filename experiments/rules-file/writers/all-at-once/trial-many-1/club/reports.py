"""The commands. Each returns its result as a list of rows of fields."""
from club import dues
from club.errors import LineError, Refusal
from club.values import format_amount, read_year


def check(club):
    return [("ok",)]


def print_file(club):
    blocks = (
        club.members.values(), club.groups.values(), club.joins.values(),
        club.leaders.values(), club.fees.values(), club.discounts.values(),
        club.payments,
    )
    return [(record.text(),) for block in blocks
            for record in club.ordered(block)]


def find(kind, things, ident):
    if ident not in things:
        raise Refusal(f"unknown {kind} {ident}")
    return things[ident]


def roster(club, group_id):
    find("group", club.groups, group_id)
    leader = club.leaders.get(group_id)
    leader_id = leader.member if leader else None
    members = club.members_of(group_id)
    first = [(m.id, m.name, "leader") for m in members if m.id == leader_id]
    return first + [(m.id, m.name) for m in members if m.id != leader_id]


def groups(club):
    return [(g.id, g.title, str(len(club.members_of(g.id))))
            for g in club.ordered(club.groups.values())]


def show(club, member_id):
    member = find("member", club.members, member_id)
    rows = [("member", member.id, member.name)]
    if member_id in club.discounts:
        rows.append(("discount", str(club.discounts[member_id].percent)))
    rows += [("group", g.id, g.title) for g in club.groups_of(member_id)]
    payments = [p for p in club.payments if p.member == member_id]
    rows += [("paid", str(p.year), format_amount(p.cents))
             for p in club.ordered(payments)]
    return rows


def year_argument(word):
    try:
        return read_year(word)
    except LineError as error:
        raise Refusal(str(error)) from error


def amount_table(club, amount_of, year_word, group_id):
    year = year_argument(year_word)
    if group_id is None:
        members = club.ordered(club.members.values())
    else:
        find("group", club.groups, group_id)
        members = club.members_of(group_id)
    amounts = dues.positive_amounts(club, amount_of, year, members)
    rows = [(m.id, m.name, format_amount(a)) for m, a in amounts]
    if rows:
        rows.append(("total", format_amount(dues.total(amounts))))
    return rows


def bill(club, year, group=None):
    return amount_table(club, dues.owed, year, group)


def due(club, year, group=None):
    return amount_table(club, dues.still_due, year, group)


def year_row(club, year):
    members = club.members.values()

    def total_of(amount_of):
        amounts = dues.positive_amounts(club, amount_of, year, members)
        return dues.total(amounts)

    sums = (total_of(dues.owed), dues.paid(club, year),
            total_of(dues.still_due))
    return (str(year), *map(format_amount, sums))


def years(club):
    written = {fee.year for fee in club.fees.values()}
    written |= {payment.year for payment in club.payments}
    return [year_row(club, year) for year in sorted(written)]
