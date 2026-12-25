"""Entry point: python3 main.py replay [--log] | reach CELL < record."""
import sys

from commands import run


if __name__ == "__main__":
    output, code = run(sys.argv[1:], sys.stdin.read())
    sys.stdout.write(output)
    sys.exit(code)
