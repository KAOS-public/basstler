from __future__ import annotations

import argparse
import sys


def main(arguments):
    parser = argparse.ArgumentParser(prog="program")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("count")
    greet = commands.add_parser("greet")
    greet.add_argument("--loud", action="store_true")
    commands.choices["count"].add_argument("--all", action="store_true")
    parsed = parser.parse_args(arguments)
    print(parsed.command)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
