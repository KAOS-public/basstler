"""The stages that may follow `from`, each with its parser."""

from dataclasses import dataclass

from appending import parse_append
from calculation import Calculation, parse_calculation
from conditions import Condition, parse_condition
from errors import BadQuery
from grouping import parse_group
from joining import parse_join
from lexis import name_key
from limiting import parse_first, parse_last
from pivoting import parse_pivot
from table import Table
from values import MISSING, Column


@dataclass(frozen=True)
class Select:
    columns: list

    def apply(self, table, tables):
        # A column that is named again, in whatever letters, is taken once.
        indexes = dict.fromkeys(table.column_index(name) for name in self.columns)
        columns = [table.columns[index] for index in indexes]
        rows = [[row[index] for index in indexes] for row in table.rows]
        return Table(columns, rows)


@dataclass(frozen=True)
class Renaming:
    old: str
    new: str


@dataclass(frozen=True)
class Rename:
    renamings: list

    def apply(self, table, tables):
        # All old names are looked up in the table as it was before the stage.
        new_names = {
            table.column_index(renaming.old): renaming.new
            for renaming in self.renamings
        }
        columns = [
            new_names.get(index, column) for index, column in enumerate(table.columns)
        ]
        return Table(columns, table.rows)


@dataclass(frozen=True)
class Where:
    condition: Condition

    def apply(self, table, tables):
        passes = self.condition.predicate(table)
        return Table(table.columns, [row for row in table.rows if passes(row)])


@dataclass(frozen=True)
class Let:
    name: str
    calculation: Calculation

    def apply(self, table, tables):
        read = self.calculation.reader(table)
        rows = [[*row, read(row)] for row in table.rows]
        return Table([*table.columns, self.name], rows)


@dataclass(frozen=True)
class Save:
    """The last stage of a query whose result is kept rather than printed."""

    name: str

    def apply(self, table, tables):
        # Kept only when the result has passed the checks that follow a stage.
        return table


@dataclass(frozen=True)
class SortColumn:
    column: Column
    descending: bool

    def sorted_rows(self, table, rows):
        """Returns the rows ordered by this column; equal rows keep their order.

        A missing value has no place in the order of `<`, so its rows come last,
        in either direction.
        """
        read = self.column.reader(table)
        present = [row for row in rows if read(row) is not MISSING]
        missing = [row for row in rows if read(row) is MISSING]
        return sorted(present, key=read, reverse=self.descending) + missing


@dataclass(frozen=True)
class Sort:
    sort_columns: list

    def apply(self, table, tables):
        rows = table.rows
        # Sorting keeps the order of equal rows, so the first column goes last.
        for sort_column in reversed(self._first_mentions(table)):
            rows = sort_column.sorted_rows(table, rows)
        return Table(table.columns, rows)

    def _first_mentions(self, table):
        """Returns the sort columns without those that name a column again."""
        firsts = {}
        for sort_column in self.sort_columns:
            index = table.column_index(sort_column.column.name)
            firsts.setdefault(index, sort_column)
        return list(firsts.values())


def parse_let(tokens):
    name = tokens.name()
    tokens.expect("=")
    return Let(name, parse_calculation(tokens))


def parse_rename(tokens):
    renamings = tokens.list_of(lambda: _parse_renaming(tokens))
    old_keys = {name_key(renaming.old) for renaming in renamings}
    if len(old_keys) < len(renamings):
        raise BadQuery()
    return Rename(renamings)


def _parse_renaming(tokens):
    old = tokens.name()
    tokens.expect("as")
    return Renaming(old, tokens.name())


def parse_save(tokens):
    name = tokens.name()
    # Nothing may follow, as `save` can only be the last stage.
    if not tokens.at_end():
        raise BadQuery()
    return Save(name)


def parse_select(tokens):
    return Select(tokens.list_of(tokens.name))


def parse_sort(tokens):
    return Sort(tokens.list_of(lambda: _parse_sort_column(tokens)))


def _parse_sort_column(tokens):
    column = Column(tokens.name())
    return SortColumn(column, descending=tokens.accept("desc"))


def parse_where(tokens):
    return Where(parse_condition(tokens))


STAGE_PARSERS = {
    "append": parse_append,
    "first": parse_first,
    "group": parse_group,
    "join": parse_join,
    "last": parse_last,
    "let": parse_let,
    "pivot": parse_pivot,
    "rename": parse_rename,
    "save": parse_save,
    "select": parse_select,
    "sort": parse_sort,
    "where": parse_where,
}
