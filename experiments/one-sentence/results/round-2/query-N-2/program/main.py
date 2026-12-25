"""Entry point: reads values from the command line, then tables and queries
from standard input.
"""
import sys

from interpreter import Interpreter
from parameters import read_arguments


def main(arguments):
    given = read_arguments(arguments)
    if given is None:
        print("error: bad arguments")
        return 2
    interpreter = Interpreter(sys.stdout, given)
    interpreter.run(sys.stdin)
    return 1 if interpreter.failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
