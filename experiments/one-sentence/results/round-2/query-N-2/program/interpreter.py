"""Goes through the input, storing tables and answering queries."""
from errors import QueryError
from query import parse_query
from table import name_key, read_table
from tokens import is_name
from values import printed_field, shown_value


def numbered_lines(stream):
    """Yield (number, stripped line) for every line that is not blank."""
    for number, line in enumerate(stream, start=1):
        if line.strip():
            yield number, line.strip()


def table_name(line):
    """Return the name if the line opens a table, otherwise None."""
    words = line.split()
    if len(words) == 2 and words[0] == "table" and is_name(words[1]):
        return words[1]
    return None


class Interpreter:
    def __init__(self, output, given):
        self.output = output
        self.given = given  # the values from the command line
        self.tables = {}
        self.failed = False

    def run(self, stream):
        numbered = numbered_lines(stream)
        for number, line in numbered:
            name = table_name(line)
            if name is None:
                self.answer(number, line)
            else:
                self.tables[name_key(name)] = read_table(text for _, text in numbered)

    def answer(self, number, line):
        try:
            result = parse_query(line, self.given).run(self.tables)
        except QueryError as error:
            self.failed = True
            self.write(f"error line {number}: {error}")
            self.write("")
        else:
            if result is not None:  # a saved result is not printed
                self.print_table(result)

    def print_table(self, table):
        self.write_fields(table.columns)
        for row in table.rows:
            self.write_fields(map(shown_value, row))
        self.write("")

    def write_fields(self, fields):
        self.write(",".join(map(printed_field, fields)))

    def write(self, text):
        self.output.write(text + "\n")
