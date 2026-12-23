"""Reads tables and queries from standard input and prints the query results.

Each `--set <name>=<value>` argument gives the queries a value `$<name>`.
"""

import sys

from arguments import BadArguments, read_settings
from script import run_script


def main():
    # Cells must come out as written, whatever the locale says.
    for stream in (sys.stdin, sys.stdout):
        stream.reconfigure(encoding="utf-8", errors="surrogateescape")
    try:
        settings = read_settings(sys.argv[1:])
    except BadArguments:
        print("error: bad arguments")
        return 2
    return run_script(sys.stdin, sys.stdout, settings)


if __name__ == "__main__":
    sys.exit(main())
