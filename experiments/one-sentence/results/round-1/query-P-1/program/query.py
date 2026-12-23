"""Parses a query completely before running it, so `bad query` comes first."""

import re
from dataclasses import dataclass
from decimal import Decimal
from functools import partial

from calculation import Calculation, parse_calculation
from conditions import Condition, parse_condition
from errors import BadQuery, UnknownTable
from grouping import EVERY_ROW, FUNCTIONS, Aggregate, Measure
from tables import name_key
from tokens import Tokens
from values import Column


@dataclass(frozen=True)
class Select:
    columns: list

    def apply(self, table, tables):
        return table.select(self.columns)


@dataclass(frozen=True)
class Rename:
    renamings: list

    def apply(self, table, tables):
        return table.rename(self.renamings)


@dataclass(frozen=True)
class Where:
    condition: Condition

    def apply(self, table, tables):
        # The tester is made before any row, so unknown columns are always found.
        return table.filter(self.condition.tester(table))


@dataclass(frozen=True)
class Let:
    name: str
    calculation: Calculation

    def apply(self, table, tables):
        return table.add_column(self.name, self.calculation.reader(table))


@dataclass(frozen=True)
class SortColumn:
    column: Column
    descending: bool


@dataclass(frozen=True)
class Sort:
    columns: list

    def apply(self, table, tables):
        # The readers are made before any row, in the order of the query.
        orders = [(c.column.reader(table), c.descending) for c in self.columns]
        return table.sort(orders)


@dataclass(frozen=True)
class Group:
    columns: list
    aggregates: list

    def apply(self, table, tables):
        return table.group(self.columns, self.aggregates)


@dataclass(frozen=True)
class Pivot:
    column: str
    measure: Measure

    def apply(self, table, tables):
        return table.pivot(self.column, self.measure)


@dataclass(frozen=True)
class Join:
    table_name: str
    left: str
    right: str

    def apply(self, table, tables):
        # The table is looked up first, so it is reported before its columns.
        other = find_table(tables, self.table_name)
        return table.join(other, self.left, self.right)


@dataclass(frozen=True)
class Append:
    table_name: str

    def apply(self, table, tables):
        return table.append(find_table(tables, self.table_name))


@dataclass(frozen=True)
class Limit:
    count: int
    columns: list  # rows are counted apart for each combination in these
    from_end: bool

    def apply(self, table, tables):
        return table.limit(self.count, self.columns, self.from_end)


def find_table(tables, name):
    """Returns the table that a query calls `name`."""
    key = name_key(name)
    if key not in tables:
        raise UnknownTable(name)
    return tables[key]


@dataclass(frozen=True)
class Query:
    table_name: str
    stages: list
    save_as: str | None = None  # the name given by a closing `save`

    def run(self, tables):
        """Returns the table to print, or None if it was saved instead.

        A saved table is put into `tables`, only after all stages succeeded.
        """
        table = find_table(tables, self.table_name)
        for stage in self.stages:
            # A stage finds its unknown names itself, so they come first.
            table = stage.apply(table, tables)
            table.check_distinct_names()
        if self.save_as is None:
            return table
        # Tables are never changed, so this one stays as it is now.
        tables[name_key(self.save_as)] = table
        return None


def parse_list(tokens, parse_item):
    """Parses one or more items with commas between them."""
    items = [parse_item(tokens)]
    while tokens.accept(","):
        items.append(parse_item(tokens))
    return items


def parse_select(tokens):
    return Select(parse_list(tokens, Tokens.take_name))


def parse_renaming(tokens):
    """Parses `<old> as <new>`."""
    old = tokens.take_name()
    tokens.expect("as")
    return old, tokens.take_name()


def parse_rename(tokens):
    renamings = parse_list(tokens, parse_renaming)
    if len({name_key(old) for old, _ in renamings}) < len(renamings):
        raise BadQuery()
    return Rename(renamings)


def parse_sort_column(tokens):
    column = Column(tokens.take_name())
    return SortColumn(column, descending=tokens.accept("desc"))


def parse_sort(tokens):
    return Sort(parse_list(tokens, parse_sort_column))


def parse_where(tokens):
    return Where(parse_condition(tokens))


def parse_let(tokens):
    """Parses `<name> = <calculation>`."""
    name = tokens.take_name()
    tokens.expect("=")
    return Let(name, parse_calculation(tokens))


def parse_measure(tokens):
    """Parses `<function>(<column>)`; `count` takes no column."""
    word = tokens.take()
    if word not in FUNCTIONS:
        raise BadQuery()
    function = FUNCTIONS[word]
    tokens.expect("(")
    takes_column = function.takes_column
    value = Column(tokens.take_name()) if takes_column else EVERY_ROW
    tokens.expect(")")
    return Measure(function, value)


def parse_aggregate(tokens):
    """Parses `<function>(<column>) as <name>`."""
    measure = parse_measure(tokens)
    tokens.expect("as")
    return Aggregate(measure.function, measure.value, tokens.take_name())


def parse_group(tokens):
    """Parses `<columns>: <calculations>`."""
    columns = parse_list(tokens, Tokens.take_name)
    tokens.expect(":")
    return Group(columns, parse_list(tokens, parse_aggregate))


def parse_pivot(tokens):
    """Parses `<column>: <calculation>`."""
    column = tokens.take_name()
    tokens.expect(":")
    return Pivot(column, parse_measure(tokens))


def parse_join(tokens):
    """Parses `<table> on <left> = <right>`."""
    table_name = tokens.take_name()
    tokens.expect("on")
    left = tokens.take_name()
    tokens.expect("=")
    return Join(table_name, left, tokens.take_name())


def parse_append(tokens):
    return Append(tokens.take_name())


def parse_count(tokens):
    """Parses a number of rows: digits only."""
    token = tokens.take()
    if not re.fullmatch("[0-9]+", token):
        raise BadQuery()
    # Unlike `int`, `Decimal` reads numbers of any length.
    return int(Decimal(token))


def parse_limit(tokens, from_end):
    """Parses `<n>` and, if given, `by <columns>`."""
    count = parse_count(tokens)
    by = tokens.accept("by")
    columns = parse_list(tokens, Tokens.take_name) if by else []
    return Limit(count, columns, from_end)


STAGE_PARSERS = {
    "select": parse_select,
    "where": parse_where,
    "sort": parse_sort,
    "rename": parse_rename,
    "let": parse_let,
    "group": parse_group,
    "pivot": parse_pivot,
    "join": parse_join,
    "append": parse_append,
    "first": partial(parse_limit, from_end=False),
    "last": partial(parse_limit, from_end=True),
}


def parse_stage(tokens):
    word = tokens.take()
    if word not in STAGE_PARSERS:
        raise BadQuery()
    return STAGE_PARSERS[word](tokens)


def parse_save(tokens):
    """Parses the name behind `save`, which has to end the query."""
    name = tokens.take_name()
    if not tokens.at_end():
        raise BadQuery()
    return name


def parse_query(text, settings):
    tokens = Tokens(text, settings)
    tokens.expect("from")
    table_name = tokens.take_name()
    stages = []
    while not tokens.at_end():
        tokens.expect("|")
        if tokens.accept("save"):
            return Query(table_name, stages, save_as=parse_save(tokens))
        stages.append(parse_stage(tokens))
    return Query(table_name, stages)
