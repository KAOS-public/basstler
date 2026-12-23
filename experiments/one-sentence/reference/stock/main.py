"""The stock of a small shop: one JSON object per line in, one per line out."""

from __future__ import annotations

import json
import os
import sys

from session import Session


def main() -> None:
    """Answer every line of standard input before reading the next."""
    session = Session(step=int(os.environ.get("REFERENCE_STEP", "20")))
    for line in iter(sys.stdin.readline, ""):
        if line.strip():
            print(json.dumps(session.answer(json.loads(line))), flush=True)


if __name__ == "__main__":
    main()
