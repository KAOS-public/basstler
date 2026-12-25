"""A purse with a hard limit, shared by all runs. Every paid call first puts aside the most it may cost."""

import fcntl
import json
import time
import uuid
from contextlib import contextmanager
from pathlib import Path


class PurseEmpty(Exception):
    """The next call could pass the limit."""


class Purse:
    def __init__(self, path, limit=30.0, call=1.0, wait=5):
        self.path, self.limit, self.call, self.wait = Path(path), limit, call, wait
        self.path.touch()

    @contextmanager
    def locked(self):
        with self.path.open("r+") as book:
            fcntl.flock(book, fcntl.LOCK_EX)
            yield book

    @staticmethod
    def totals(book):
        """What was paid, and what open calls have put aside. A call that never reported its price stays at its full amount."""
        book.seek(0)
        aside, paid = {}, 0.0
        for line in book:
            entry = json.loads(line)
            if "aside" in entry:
                aside[entry["id"]] = entry["aside"]
            else:
                paid += entry["paid"] if entry["paid"] is not None else aside[entry["id"]]
                del aside[entry["id"]]
        return paid, sum(aside.values())

    def paid(self):
        with self.locked() as book:
            return self.totals(book)[0]

    def put_aside(self, what):
        """Wait while other open calls hold the money; give up when the paid part alone leaves too little."""
        while True:
            with self.locked() as book:
                paid, aside = self.totals(book)
                if paid + self.call > self.limit:
                    raise PurseEmpty(f"{paid:.2f} of {self.limit:.2f} dollars are paid, a call may cost {self.call:.2f}")
                if paid + aside + self.call <= self.limit:
                    key = uuid.uuid4().hex[:12]
                    book.write(json.dumps({"id": key, "aside": self.call, "what": what}) + "\n")
                    return key
            time.sleep(self.wait)

    def pay(self, key, dollars):
        """Close a call. None means that its price is unknown; then it counts in full."""
        with self.locked() as book:
            book.seek(0, 2)
            book.write(json.dumps({"id": key, "paid": dollars}) + "\n")
