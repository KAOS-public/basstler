"""
A process that goes on writing, as one git leaves behind can: a number a line, each in a
write of its own, until its stdin ends.

Run as ``counting_process.py``.
"""

from __future__ import annotations

import itertools
import os
import sys
import threading

if __name__ == "__main__":
    told_to_end = threading.Thread(target=sys.stdin.read, daemon=True)
    told_to_end.start()
    for number in itertools.count():
        os.write(sys.stdout.fileno(), f"{number}\n".encode())
        if not told_to_end.is_alive():
            break
