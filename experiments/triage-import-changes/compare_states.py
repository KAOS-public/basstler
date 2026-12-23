"""
Prints what each state of the triage still calls mechanical, and the files each step
sends back to the reviewer.

``python experiments/triage-import-changes/compare_states.py pull-requests`` compares the
results of the pull requests, ``commits`` those of the single commits.
"""

from __future__ import annotations

import itertools
import json
import sys
from pathlib import Path
from basstler.text_file import TextFile

STATES = ("main", "branch", "with-the-commit", "with-both-commits")
"""
The states measured, in the order they build on each other.
"""


def main(measured: str) -> None:
    """
    :param measured: The first part of the names of the result files.
    """
    results = Path(__file__).parent / "results"
    mechanical = {}
    for state in STATES:
        found = json.loads(TextFile(path=results / f"{measured}-{state}.json").read())
        mechanical[state] = {
            (number, path): kinds
            for number, entry in found.items()
            for path, kinds in entry["mechanical"].items()
        }
        total = sum(entry["python_files"] for entry in found.values())
        imports = sum("imports" in kinds for kinds in mechanical[state].values())
        print(
            f"{state}: {len(mechanical[state])} mechanical of {total} changed Python "
            f"files in {len(found)}, {imports} of them with changed imports"
        )
    for before, after in itertools.pairwise(STATES):
        back = mechanical[before].keys() - mechanical[after].keys()
        new = mechanical[after].keys() - mechanical[before].keys()
        print(
            f"{before} -> {after}: {len(back)} sent back, {len(new)} newly mechanical"
        )
        for number, path in sorted(back, key=lambda item: int(item[0])):
            print(f"    {number} {path} {mechanical[before][number, path]}")


if __name__ == "__main__":
    main(*sys.argv[1:])
