"""Start of the program: python3 main.py <command>."""
import sys

from club.cli import run


def read_stdin():
    return sys.stdin.buffer.read().decode("utf-8")


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="surrogateescape")
    lines, code = run(sys.argv[1:], read_stdin)
    for line in lines:
        print(line)
    return code


if __name__ == "__main__":
    sys.exit(main())
