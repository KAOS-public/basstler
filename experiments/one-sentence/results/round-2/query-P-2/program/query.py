"""Parses a query line and runs it against the known tables."""

from stages import STAGE_PARSERS, Save
from table import find_table, put_table
from tokens import TokenStream


def run_query(line, tables, given):
    """Returns the resulting table or raises a QueryError.

    A query that ends with `save` puts its result into the tables instead and
    returns None. The keys of tables are the name keys of the table names;
    given holds the values set at the start, as parse_value() takes them.
    """
    # The whole line is parsed first, so `bad query` goes before other errors.
    table_name, stages = _parse(line, given)
    table = find_table(tables, table_name)
    for stage in stages:
        table = stage.apply(table, tables)
        # A stage reports unknown names itself, so those errors come first.
        table.check_column_names()
    if stages and isinstance(stages[-1], Save):
        put_table(tables, stages[-1].name, table)
        return None
    return table


def _parse(line, given):
    tokens = TokenStream(line, given)
    tokens.expect("from")
    table_name = tokens.name()
    stages = []
    while not tokens.at_end():
        tokens.expect("|")
        stages.append(_parse_stage(tokens))
    return table_name, stages


def _parse_stage(tokens):
    parse = tokens.one_of(STAGE_PARSERS)
    return parse(tokens)
