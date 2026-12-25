"""Parses a whole query first, then runs it, so that bad syntax wins."""

import re
from dataclasses import dataclass
from decimal import Decimal
from functools import partial

from calculation import Calculation, Column, parse_calculation
from condition import Condition, parse_condition
from errors import BadQuery, UnknownTable
from group import Count, Group, Summary, average, total
from lexer import Tokens
from limit import Limit
from pivot import Pivot
from table import name_key
from values import cell_of

ROW_COUNT = re.compile(r"[0-9]+")

# For each word: how to combine the values, and whether they must be numbers.
SUMMARIES = {
    "sum": (total, True),
    "average": (average, True),
    "min": (min, False),
    "max": (max, False),
}


def find_table(tables, name):
    """Finds a table by name; an error shows the name as it was asked."""
    table = tables.get(name_key(name))
    if table is None:
        raise UnknownTable(name)
    return table


@dataclass
class Select:
    columns: list

    def apply(self, table, tables):
        return table.select(self.columns)


def first_mentions(items, name_of):
    """Drops items naming a column again, keeping each where it first stands."""
    first = {}
    for item in items:
        first.setdefault(name_key(name_of(item)), item)
    return list(first.values())


def parse_list(tokens, parse_item):
    """Parses one or more items with commas between them."""
    items = [parse_item(tokens)]
    while tokens.accept(","):
        items.append(parse_item(tokens))
    return items


def parse_names(tokens):
    """Parses a list of column names, ignoring one named again."""
    names = parse_list(tokens, Tokens.take_name)
    return first_mentions(names, lambda name: name)


def parse_select(tokens):
    return Select(parse_names(tokens))


@dataclass
class Rename:
    renamings: list

    def apply(self, table, tables):
        return table.rename(self.renamings)


def parse_renaming(tokens):
    """Parses `<old> as <new>` into the pair of names."""
    old = tokens.take_name()
    return old, parse_new_name(tokens)


def parse_rename(tokens):
    renamings = parse_list(tokens, parse_renaming)
    if len(first_mentions(renamings, lambda pair: pair[0])) < len(renamings):
        raise BadQuery()
    return Rename(renamings)


@dataclass
class Where:
    condition: Condition

    def apply(self, table, tables):
        return table.filter(self.condition.row_test(table))


@dataclass
class SortColumn:
    column: Column
    descending: bool


@dataclass
class Sort:
    order: list

    def apply(self, table, tables):
        readers = [
            (item.column.key_reader(table), item.descending) for item in self.order
        ]
        # Sorting is stable, so the column that counts most is sorted by last.
        for key, descending in reversed(readers):
            table = table.sort(key, descending)
        return table


def parse_where(tokens):
    return Where(parse_condition(tokens))


def parse_sort_column(tokens):
    column = Column(tokens.take_name())
    return SortColumn(column, descending=tokens.accept("desc"))


def parse_sort(tokens):
    order = parse_list(tokens, parse_sort_column)
    return Sort(first_mentions(order, lambda item: item.column.name))


@dataclass
class Let:
    name: str
    calculation: Calculation

    def apply(self, table, tables):
        key = self.calculation.key_reader(table)
        return table.add_column(self.name, lambda row: cell_of(key(row)))


def parse_let(tokens):
    name = tokens.take_name()
    tokens.expect("=")
    return Let(name, parse_calculation(tokens))


def parse_new_name(tokens):
    """Parses `as <name>`."""
    tokens.expect("as")
    return tokens.take_name()


def parse_count(tokens):
    """Parses what follows `count(`."""
    tokens.expect(")")
    return Count()


def parse_summary(word, tokens):
    """Parses what follows `<word>(`."""
    if word not in SUMMARIES:
        raise BadQuery()
    column = Column(tokens.take_name())
    tokens.expect(")")
    return Summary(column, *SUMMARIES[word])


def parse_aggregate(tokens):
    """Parses a calculation over many rows, such as `sum(<column>)`."""
    word = tokens.take()
    tokens.expect("(")
    if word == "count":
        return parse_count(tokens)
    return parse_summary(word, tokens)


def parse_group_calculation(tokens):
    """Parses `<aggregate> as <name>` into the two."""
    aggregate = parse_aggregate(tokens)
    return aggregate, parse_new_name(tokens)


def parse_group(tokens):
    columns = parse_names(tokens)
    tokens.expect(":")
    named = parse_list(tokens, parse_group_calculation)
    calculations, names = zip(*named)
    return Group(columns, calculations, names)


def parse_pivot(tokens):
    """Parses `<column>: <aggregate>`."""
    column = tokens.take_name()
    tokens.expect(":")
    return Pivot(column, parse_aggregate(tokens))


@dataclass
class Join:
    table_name: str
    left: str
    right: str

    def apply(self, table, tables):
        other = find_table(tables, self.table_name)
        return table.join(other, self.left, self.right)


def parse_join(tokens):
    """Parses `<table> on <left> = <right>`."""
    table_name = tokens.take_name()
    tokens.expect("on")
    left = tokens.take_name()
    tokens.expect("=")
    return Join(table_name, left, tokens.take_name())


@dataclass
class Append:
    table_name: str

    def apply(self, table, tables):
        return table.append(find_table(tables, self.table_name))


def parse_append(tokens):
    return Append(tokens.take_name())


def parse_row_count(tokens):
    """Parses a number written with digits only, of any length."""
    token = tokens.take()
    if not ROW_COUNT.fullmatch(token):
        raise BadQuery()
    return int(Decimal(token))


def parse_limit(tokens, from_end):
    """Parses `<n>`, with or without `by <columns>`."""
    count = parse_row_count(tokens)
    columns = parse_names(tokens) if tokens.accept("by") else []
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
    parser = STAGE_PARSERS.get(tokens.take())
    if parser is None:
        raise BadQuery()
    return parser(tokens)


def parse_save(tokens):
    """Parses the `<name>` of a `save`; nothing may follow it."""
    name = tokens.take_name()
    if not tokens.at_end():
        raise BadQuery()
    return name


def parse_query(line, values):
    """Returns the table's name, the stages, and the name to save as or None."""
    tokens = Tokens(line, values)
    tokens.expect("from")
    table_name = tokens.take_name()
    stages = []
    save_name = None
    while not tokens.at_end():
        tokens.expect("|")
        if tokens.accept("save"):
            save_name = parse_save(tokens)
        else:
            stages.append(parse_stage(tokens))
    return table_name, stages, save_name


def run_query(line, tables, values):
    """Returns the table to print, or None if the query saved it instead.

    tables maps name keys to tables; only a query without errors changes it.
    values maps name keys to the keys of the values given at the start.
    """
    table_name, stages, save_name = parse_query(line, values)
    table = find_table(tables, table_name)
    for stage in stages:
        table = stage.apply(table, tables)
        table.check_unique_names()
    if save_name is None:
        return table
    tables[name_key(save_name)] = table
    return None
