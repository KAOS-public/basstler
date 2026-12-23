import json
import sys

from bank import Bank
from commands import answer


def serve(lines, output):
    bank = Bank()
    for line in lines:
        reply = answer(bank, json.loads(line))
        # Flushed so the answer is out before the next line is read.
        print(json.dumps(reply), file=output, flush=True)


if __name__ == "__main__":
    # An amount has no upper limit; Python would otherwise refuse very long integers.
    sys.set_int_max_str_digits(0)
    serve(sys.stdin, sys.stdout)
