"""Guest house bookings: one JSON request per input line, one answer per line."""
import json
import sys

from app import answer
from model import House


def main():
    # Numbers of any length are valid JSON and must not stop the program.
    sys.set_int_max_str_digits(0)
    house = House()
    for line in iter(sys.stdin.buffer.readline, b""):
        print(json.dumps(answer(house, json.loads(line))), flush=True)


if __name__ == "__main__":
    main()
