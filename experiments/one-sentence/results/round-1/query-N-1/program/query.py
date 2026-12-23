"""Reading and answering one query."""

from stages import STAGES
from syntax import Tokens
from table import QueryError, find_table


def parse_query(line, values):
    """Return the table name and the stages of a query."""
    tokens = Tokens(line, values)
    tokens.expect("from")
    table_name = tokens.take_name()
    stages = []
    while not tokens.at_end():
        tokens.expect("|")
        stages.append(_parse_stage(tokens))
    return table_name, stages


def _parse_stage(tokens):
    stage = STAGES.get(tokens.take())
    if stage is None:
        raise QueryError("bad query")
    return stage.parse(tokens)


def run_query(line, tables, values):
    """Return the table to print, or None if the query saved it instead."""
    # The whole line is parsed first, so that `bad query` goes before the rest.
    table_name, stages = parse_query(line, values)
    table = find_table(tables, table_name)
    for stage in stages:
        table = stage.apply(table, tables)
    return table
