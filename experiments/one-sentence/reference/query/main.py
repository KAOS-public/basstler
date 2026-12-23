"""A small query language over tables, read from standard input."""

import os
import re
import sys
from collections import namedtuple
from dataclasses import dataclass, field
from fractions import Fraction

STEP = int(os.environ.get("REFERENCE_STEP") or 20)
NUMBER = re.compile(r"-?[0-9]+(\.[0-9]+)?")
NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]*")
TOKEN = re.compile(
    r"""\s*(?:(?P<text>"(?:[^"]|"")*")
    |(?P<number>[0-9]+(?:\.[0-9]+)?)(?![A-Za-z0-9_.])
    |(?P<name>[A-Za-z][A-Za-z0-9_]*)
    |\$(?P<setting>[A-Za-z][A-Za-z0-9_]*)
    |(?P<sign>!=|<=|>=|[=<>|,:()+\-*/&]))""",
    re.VERBOSE,
)

Token = namedtuple("Token", "kind text start end")


# %% errors


class QueryError(Exception):
    """An error reported in place of a query's result."""


class BadQuery(QueryError):
    """The query is malformed."""

    def __init__(self):
        super().__init__("bad query")


# %% values: Fraction, non-empty str, or None for missing


class WrittenNumber(Fraction):
    """A number of an input table that remembers how it was written."""

    written = ""


def read_value(text):
    if NUMBER.fullmatch(text):
        value = WrittenNumber(text)
        value.written = text
        return value
    return text or None


def show(value):
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if STEP < 7:
        return value.written
    hundredths = int(abs(value) * 100 + Fraction(1, 2))
    text = f"{hundredths // 100}.{hundredths % 100:02d}".rstrip("0").rstrip(".")
    return "-" + text if value < 0 and hundredths else text


def output_cell(text):
    if STEP >= 13 and (re.search('[,"]', text) or text != text.strip(" ")):
        return '"' + text.replace('"', '""') + '"'
    return text


def order_key(value):
    return (isinstance(value, str), value)


def require_number(value):
    if isinstance(value, str):
        raise QueryError(f"not a number: {value}")


def compare(sign, left, right):
    if left is None or right is None:
        return False
    left, right = order_key(left), order_key(right)
    if sign == "=":
        return left == right
    if sign == "!=":
        return left != right
    if sign == "<":
        return left < right
    if sign == "<=":
        return left <= right
    if sign == ">":
        return left > right
    return left >= right


def calculate(sign, left, right):
    if left is None or right is None:
        return None
    if sign == "&":
        return show(left) + show(right)
    require_number(left)
    require_number(right)
    if sign == "+":
        return left + right
    if sign == "-":
        return left - right
    if sign == "*":
        return left * right
    if right == 0:
        if STEP < 17:
            raise QueryError("division by zero")
        return None
    return left / right


FUNCTIONS = {
    "upper": lambda text: text.upper(),
    "lower": lambda text: text.lower(),
    "length": lambda text: Fraction(len(text)),
}


def call(function, value):
    return None if value is None else FUNCTIONS[function](show(value))


# %% tables


@dataclass
class Table:
    columns: list
    rows: list = field(default_factory=list)

    def __post_init__(self):
        self.places = {}
        for place, name in enumerate(self.columns):
            if name.lower() in self.places:
                raise QueryError(f"duplicate column {name}")
            self.places[name.lower()] = place

    def place(self, name):
        if name.lower() not in self.places:
            raise QueryError(f"unknown column {name}")
        return self.places[name.lower()]

    def unique_places(self, names):
        return list(dict.fromkeys([self.place(name) for name in names]))

    def show(self):
        lines = [self.columns] + [[show(value) for value in row] for row in self.rows]
        return "".join(",".join(map(output_cell, line)) + "\n" for line in lines)


class Tables:
    """All tables known so far, and the values set at the start."""

    def __init__(self, settings):
        self.settings = settings
        self.by_name = {}

    def find(self, name):
        if name.lower() not in self.by_name:
            raise QueryError(f"unknown table {name}")
        return self.by_name[name.lower()]

    def put(self, name, table):
        self.by_name[name.lower()] = table


def combination(row, places):
    return tuple(row[place] for place in places)


# %% expressions


@dataclass
class Expression:
    """Names in the order written, and a function of (table, row, settings)."""

    names: list
    work_out: object

    def check(self, table, tables):
        for kind, name in self.names:
            if kind == "name":
                table.place(name)
            elif name.lower() not in tables.settings:
                raise QueryError(f"unknown value {name}")


def constant(value):
    return Expression([], lambda *context: value)


def column(name):
    return Expression(
        [("name", name)], lambda table, row, settings: row[table.place(name)]
    )


def setting(name):
    return Expression(
        [("setting", name)], lambda table, row, settings: settings[name.lower()]
    )


def binary(function, sign, left, right):
    return Expression(
        left.names + right.names,
        lambda *context: function(
            sign, left.work_out(*context), right.work_out(*context)
        ),
    )


# %% aggregates


@dataclass
class Aggregate:
    kind: str
    column: str = None

    def place(self, table):
        return None if self.column is None else table.place(self.column)

    def check_row(self, row, place):
        if self.kind in ("sum", "average"):
            require_number(row[place])

    def over(self, rows, place):
        if self.kind == "count":
            return Fraction(len(rows))
        values = [row[place] for row in rows if row[place] is not None]
        if not values:
            return None
        if self.kind == "min":
            return min(values, key=order_key)
        if self.kind == "max":
            return max(values, key=order_key)
        total = sum(values, Fraction(0))
        return total if self.kind == "sum" else total / len(values)


# %% stages


@dataclass
class Select:
    columns: list

    def run(self, table, tables):
        places = table.unique_places(self.columns)
        return Table(
            [table.columns[place] for place in places],
            [combination(row, places) for row in table.rows],
        )


@dataclass
class Where:
    condition: Expression

    def run(self, table, tables):
        self.condition.check(table, tables)
        return Table(
            table.columns,
            [
                row
                for row in table.rows
                if self.condition.work_out(table, row, tables.settings)
            ],
        )


@dataclass
class Sort:
    keys: list

    def run(self, table, tables):
        first_mentions = {}
        for name, descending in self.keys:
            first_mentions.setdefault(table.place(name), descending)
        rows = list(table.rows)
        for place, descending in reversed(first_mentions.items()):
            present = [row for row in rows if row[place] is not None]
            missing = [row for row in rows if row[place] is None]
            present.sort(key=lambda row: order_key(row[place]), reverse=descending)
            rows = present + missing
        return Table(table.columns, rows)


@dataclass
class Rename:
    pairs: list

    def run(self, table, tables):
        columns = list(table.columns)
        for old, new in self.pairs:
            columns[table.place(old)] = new
        return Table(columns, table.rows)


@dataclass
class Let:
    name: str
    expression: Expression

    def run(self, table, tables):
        self.expression.check(table, tables)
        result = Table(table.columns + [self.name])
        for row in table.rows:
            value = self.expression.work_out(table, row, tables.settings)
            result.rows.append((*row, value))
        return result


@dataclass
class Group:
    columns: list
    aggregates: list

    def run(self, table, tables):
        places = table.unique_places(self.columns)
        aggregates = [(each, each.place(table)) for each, name in self.aggregates]
        result = Table(
            [table.columns[place] for place in places]
            + [name for each, name in self.aggregates]
        )
        groups = {}
        for row in table.rows:
            for aggregate, place in aggregates:
                aggregate.check_row(row, place)
            groups.setdefault(combination(row, places), []).append(row)
        for key, rows in groups.items():
            result.rows.append(
                (*key, *(each.over(rows, place) for each, place in aggregates))
            )
        return result


@dataclass
class Join:
    table: str
    left: str
    right: str

    def run(self, table, tables):
        other = tables.find(self.table)
        left, right = table.place(self.left), other.place(self.right)
        kept = [place for place in range(len(other.columns)) if place != right]
        return Table(
            table.columns + [other.columns[place] for place in kept],
            [
                (*row, *combination(partner, kept))
                for row in table.rows
                for partner in other.rows
                if compare("=", row[left], partner[right])
            ],
        )


@dataclass
class Edge:
    """The first or last rows, overall or of each combination."""

    word: str
    count: int
    columns: list

    def run(self, table, tables):
        places = table.unique_places(self.columns)
        rows = table.rows if self.word == "first" else table.rows[::-1]
        seen, kept = {}, []
        for row in rows:
            key = combination(row, places)
            seen[key] = seen.get(key, 0) + 1
            if seen[key] <= self.count:
                kept.append(row)
        return Table(table.columns, kept if self.word == "first" else kept[::-1])


@dataclass
class Pivot:
    column: str
    aggregate: Aggregate

    def run(self, table, tables):
        pivot = table.place(self.column)
        place = self.aggregate.place(table)
        rows = [row for row in table.rows if row[pivot] is not None]
        kept = [i for i in range(len(table.columns)) if i not in (pivot, place)]
        values = sorted({row[pivot] for row in rows}, key=order_key)
        result = Table(
            [table.columns[i] for i in kept] + [show(value) for value in values]
        )
        groups = {}
        for row in rows:
            self.aggregate.check_row(row, place)
            cells = groups.setdefault(combination(row, kept), {})
            cells.setdefault(row[pivot], []).append(row)
        for key, cells in groups.items():
            result.rows.append(
                (
                    *key,
                    *(
                        self.aggregate.over(cells[value], place)
                        if value in cells
                        else None
                        for value in values
                    ),
                )
            )
        return result


@dataclass
class Append:
    table: str

    def run(self, table, tables):
        other = tables.find(self.table)
        added = [name for name in other.columns if name.lower() not in table.places]
        result = Table(table.columns + added)
        result.rows = [(*row, *[None] * len(added)) for row in table.rows]
        places = [other.places.get(name.lower()) for name in result.columns]
        for row in other.rows:
            result.rows.append(
                tuple(None if place is None else row[place] for place in places)
            )
        return result


# %% parser


@dataclass
class Query:
    table: str
    stages: list
    save_as: str = None

    def run(self, tables):
        """The text to print."""
        table = tables.find(self.table)
        for stage in self.stages:
            table = stage.run(table, tables)
        if self.save_as is None:
            return table.show() + "\n"
        tables.put(self.save_as, table)
        return ""


class Parser:
    def __init__(self, line):
        self.tokens = []
        self.position = 0
        place = 0
        while place < len(line):
            match = TOKEN.match(line, place)
            if not match:
                raise BadQuery
            self.tokens.append(Token(match.lastgroup, match[match.lastgroup], *match.span(match.lastgroup)))
            place = match.end()
        self.tokens.append(Token("end", "", place, place))

    # basic steps

    def peek(self):
        return self.tokens[self.position]

    def next(self, kind):
        token = self.peek()
        if token.kind != kind:
            raise BadQuery
        self.position += 1
        return token.text

    def accept(self, *texts):
        """The next word or sign if it is one of the texts, else None."""
        token = self.peek()
        if token.kind not in ("name", "sign") or token.text not in texts:
            return None
        self.position += 1
        return token.text

    def expect(self, text):
        if not self.accept(text):
            raise BadQuery

    def listed(self, parse):
        items = [parse()]
        while self.accept(","):
            items.append(parse())
        return items

    def name(self):
        return self.next("name")

    def names(self):
        return self.listed(self.name)

    # query and stages

    def query(self):
        self.expect("from")
        query = Query(self.name(), [])
        while self.accept("|"):
            if self.accept("save"):
                query.save_as = self.name()
                break
            query.stages.append(self.stage())
        self.next("end")
        return query

    def stage(self):
        word = self.name()
        if word == "select":
            return Select(self.names())
        if word == "where":
            return Where(self.either())
        if word == "sort":
            return Sort(self.listed(lambda: (self.name(), bool(self.accept("desc")))))
        if word == "rename":
            pairs = self.listed(lambda: self.with_new_name(self.name))
            if len({old.lower() for old, new in pairs}) < len(pairs):
                raise BadQuery
            return Rename(pairs)
        if word == "let":
            name = self.name()
            self.expect("=")
            return Let(name, self.calculation())
        if word == "group":
            columns = self.names()
            self.expect(":")
            return Group(
                columns, self.listed(lambda: self.with_new_name(self.aggregate))
            )
        if word == "join":
            table = self.name()
            self.expect("on")
            left = self.name()
            self.expect("=")
            return Join(table, left, self.name())
        if word in ("first", "last"):
            count = self.next("number")
            if "." in count:
                raise BadQuery
            return Edge(word, int(count), self.names() if self.accept("by") else [])
        if word == "pivot":
            name = self.name()
            self.expect(":")
            return Pivot(name, self.aggregate())
        if word == "append":
            return Append(self.name())
        raise BadQuery

    def with_new_name(self, parse):
        item = parse()
        self.expect("as")
        return item, self.name()

    def aggregate(self):
        kind = self.accept("count", "sum", "average", "min", "max")
        if not kind:
            raise BadQuery
        self.expect("(")
        aggregate = Aggregate(kind, None if kind == "count" else self.name())
        self.expect(")")
        return aggregate

    # conditions

    def either(self):
        left = self.both()
        while self.accept("or"):
            left = self.short_circuit(left, self.both(), True)
        return left

    def both(self):
        left = self.negation()
        while self.accept("and"):
            left = self.short_circuit(left, self.negation(), False)
        return left

    @staticmethod
    def short_circuit(left, right, decisive):
        return Expression(
            left.names + right.names,
            lambda *context: decisive
            if left.work_out(*context) == decisive
            else right.work_out(*context),
        )

    def negation(self):
        if self.accept("not"):
            inner = self.negation()
            return Expression(
                inner.names, lambda *context: not inner.work_out(*context)
            )
        # A parenthesis may open a calculation or a condition.
        start = self.position
        try:
            return self.comparison()
        except BadQuery:
            self.position = start
        self.expect("(")
        inner = self.either()
        self.expect(")")
        return inner

    def comparison(self):
        left = self.calculation()
        if self.accept("is"):
            negated = bool(self.accept("not"))
            self.expect("missing")
            return Expression(
                left.names,
                lambda *context: (left.work_out(*context) is None) != negated,
            )
        sign = self.accept("=", "!=", "<", "<=", ">", ">=")
        if not sign:
            raise BadQuery
        return binary(compare, sign, left, self.calculation())

    # calculations

    def chain(self, operand, *signs):
        left = operand()
        while sign := self.accept(*signs):
            left = binary(calculate, sign, left, operand())
        return left

    def calculation(self):
        return self.chain(self.addition, "&")

    def addition(self):
        return self.chain(self.multiplication, "+", "-")

    def multiplication(self):
        return self.chain(self.operand, "*", "/")

    def operand(self):
        if self.accept("("):
            inner = self.calculation()
            self.expect(")")
            return inner
        minus = self.peek()
        if self.accept("-"):
            if self.peek().start != minus.end:
                raise BadQuery
            return constant(-Fraction(self.next("number")))
        kind, text = self.peek()[:2]
        if kind not in ("text", "number", "name", "setting"):
            raise BadQuery
        self.position += 1
        if kind == "text":
            if STEP < 4 and text == '""':
                raise BadQuery
            return constant(text[1:-1].replace('""', '"') or None)
        if kind == "number":
            return constant(Fraction(text))
        if kind == "setting":
            return setting(text)
        if text in FUNCTIONS and self.accept("("):
            inner = self.calculation()
            self.expect(")")
            return Expression(
                inner.names, lambda *context: call(text, inner.work_out(*context))
            )
        return column(text)


# %% input and main program


def read_row(line):
    cells, place = [], 0
    while True:
        match = re.compile(r'\s*"((?:[^"]|"")*)"\s*(,|$)').match(line, place)
        if match:
            cells.append(match[1].replace('""', '"') or None)
        else:
            match = re.compile(r"([^,]*)(,|$)").match(line, place)
            cells.append(read_value(match[1].strip()))
        if not match[2]:
            return tuple(cells)
        place = match.end()


def read_settings(arguments):
    """The values set at the start, or None for bad arguments."""
    settings = {}
    for flag, pair in zip(arguments[::2], arguments[1::2]):
        name, equals, value = pair.partition("=")
        if flag != "--set" or not equals or not NAME.fullmatch(name):
            return None
        settings[name.lower()] = read_value(value)
    return None if len(arguments) % 2 else settings


def run(text, settings):
    tables = Tables(settings)
    failed = False
    lines = enumerate((line.strip() for line in text.split("\n")), 1)
    lines = ((number, line) for number, line in lines if line)
    for number, line in lines:
        if line.split()[0] == "table":
            columns = [name.strip() for name in next(lines)[1].split(",")]
            table = Table(columns)
            for _, row in lines:
                if row == "end":
                    break
                table.rows.append(read_row(row))
            tables.put(line.split()[1], table)
            continue
        try:
            sys.stdout.write(Parser(line).query().run(tables))
        except QueryError as error:
            failed = True
            sys.stdout.write(f"error line {number}: {error}\n\n")
    return int(failed)


def main():
    for stream in (sys.stdin, sys.stdout):
        stream.reconfigure(encoding="utf-8")
    settings = read_settings(sys.argv[1:])
    if settings is None:
        print("error: bad arguments")
        return 2
    return run(sys.stdin.read(), settings)


if __name__ == "__main__":
    sys.exit(main())
