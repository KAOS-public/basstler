from __future__ import annotations

import sys


def main(arguments):
    print(arguments[0] if arguments else "nothing")


if __name__ == "__main__":
    main(sys.argv[1:])
