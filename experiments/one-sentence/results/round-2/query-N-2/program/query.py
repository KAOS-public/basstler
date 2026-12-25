"""Parsing and running one query."""
from dataclasses import dataclass

from errors import BadQuery
from stages import STAGES
from table import find_table, name_key
from tokens import Tokens


@dataclass
class Query:
    table_name: str
    stages: list
    save_as: str | None = None  # the name after a closing `save`

    def run(self, tables):
        """Return the table to print, or None if the query saves it instead.

        A saved table is put into `tables` only after all stages have worked.
        No table is ever changed, so it can be kept as it is.
        """
        table = find_table(tables, self.table_name)
        for stage in self.stages:
            table = stage.apply(table, tables)
        if self.save_as is None:
            return table
        tables[name_key(self.save_as)] = table
        return None


def parse_stage(tokens):
    stage = STAGES.get(tokens.take())
    if stage is None:
        raise BadQuery()
    return stage.parse(tokens)


def parse_query(line, given=None):
    """Parse the whole line, so a malformed query is reported before all else."""
    tokens = Tokens(line, given or {})
    tokens.expect("from")
    query = Query(tokens.name(), [])
    while not tokens.at_end():
        tokens.expect("|")
        if tokens.accept("save"):  # not a stage in STAGES: it ends the query
            query.save_as = tokens.name()
            tokens.expect_end()
        else:
            query.stages.append(parse_stage(tokens))
    return query
