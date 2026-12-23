"""Parsing and running of queries.

A whole query is parsed before any of it runs, so that a malformed query
is reported ahead of unknown names.
"""
from functools import partial

from calculations import parse_calculation
from conditions import parse_where
from errors import BadQuery, QueryError
from grouping import parse_group
from pivoting import parse_pivot
from table import Table
from tokens import Tokens, name_key, parse_list


def parse_select(tokens):
    names = parse_list(tokens, Tokens.name)
    return lambda table: table.select(names)


def parse_order(tokens):
    """A column to sort by, as (name, whether `desc` follows it)."""
    return tokens.name(), tokens.accept("desc")


def parse_sort(tokens):
    orders = parse_list(tokens, parse_order)
    return lambda table: table.sort(orders)


def parse_let(tokens):
    name = tokens.name()
    tokens.expect("=")
    calculation = parse_calculation(tokens)
    return lambda table: table.add_column(name, calculation(table))


def parse_cut(tokens, cut):
    """`<n>` or `<n> by <names>`; `cut` is Table.first or Table.last."""
    count = tokens.whole_number()
    names = parse_list(tokens, Tokens.name) if tokens.accept("by") else []
    return lambda table: cut(table, count, names)


def parse_renaming(tokens):
    """`<old> as <new>`, as (old, new)."""
    old = tokens.name()
    tokens.expect("as")
    return old, tokens.name()


def parse_rename(tokens):
    renamings = parse_list(tokens, parse_renaming)
    if len({name_key(old) for old, _ in renamings}) < len(renamings):
        raise BadQuery()
    return lambda table: table.rename(renamings)


def parse_append(tokens, find_table):
    """`<table>`; the table is looked up when the stage runs."""
    name = tokens.name()
    return lambda table: table.append(find_table(name))


def parse_join(tokens, find_table):
    """`<table> on <left> = <right>`; the table is looked up when the stage runs."""
    name = tokens.name()
    tokens.expect("on")
    left = tokens.name()
    tokens.expect("=")
    right = tokens.name()
    return lambda table: table.join(find_table(name), left, right)


# Each parser reads what follows its word and returns a Table -> Table step.
STAGE_PARSERS = {
    "first": partial(parse_cut, cut=Table.first),
    "group": parse_group,
    "last": partial(parse_cut, cut=Table.last),
    "let": parse_let,
    "pivot": parse_pivot,
    "rename": parse_rename,
    "select": parse_select,
    "sort": parse_sort,
    "where": parse_where,
}

# These read the name of a second table, so they also need `find_table`.
TABLE_STAGE_PARSERS = {
    "append": parse_append,
    "join": parse_join,
}


def find_table(tables, name):
    """The table of that name; `tables` maps the name_key of each to it."""
    table = tables.get(name_key(name))
    if table is None:
        raise QueryError(f"unknown table {name}")
    return table


def find_value(values, name):
    """The value of that name; `values` maps the name_key of each to it."""
    if name_key(name) not in values:
        raise QueryError(f"unknown value {name}")
    return values[name_key(name)]


def parse_stage(tokens, parsers):
    parser = parsers.get(tokens.take())
    if parser is None:
        raise BadQuery()
    return parser(tokens)


def parse_query(line, find, find_value):
    """Return the source name, the stages and the name to save the result as.

    That name is None without a closing `save`; `find` gets a table by name
    and `find_value` the value of a `$` name.
    """
    parsers = dict(STAGE_PARSERS)
    for word, parser in TABLE_STAGE_PARSERS.items():
        parsers[word] = partial(parser, find_table=find)
    tokens = Tokens(line, find_value)
    tokens.expect("from")
    source = tokens.name()
    stages = []
    target = None
    while not tokens.at_end():
        tokens.expect("|")
        if tokens.accept("save"):
            target = tokens.name()
            break
        stages.append(parse_stage(tokens, parsers))
    if not tokens.at_end():
        raise BadQuery()
    return source, stages, target


def run_query(line, tables, values):
    """Answer a query; `tables` maps the name_key of each name to its table,
    `values` that of each name set on the command line to its value.

    A query that ends with `save` puts its result there and returns None.
    """
    find = partial(find_table, tables)
    source, stages, target = parse_query(line, find, partial(find_value, values))
    table = find(source)
    for stage in stages:
        table = stage(table)
        table.check_distinct_names()
    if target is None:
        return table
    tables[name_key(target)] = table
    return None
