"""What stands behind the counts: every fault after the last step, the comparison without one cause, and notes nobody asked for.

usage: details.py <results folder>. The cause left out is a wrong shape of `before`, which one example in a requirement invites.
"""

import sys
from collections import Counter
from pathlib import Path

from analyse import ARMS, chains, fault, permutation_p

EXPECTED_TEXT_FILES = {"CLAUDE.md", "statements.md", "pytest.ini", "statements/reasons.txt"}


def faults_at_the_end(records):
    return Counter(fault(r) for r in records[-1]["rows"] if not r["passed"])


def first_step(records, wanted):
    return next(r["step"] for r in records if any(not row["passed"] and fault(row) == wanted for row in r["rows"]))


def main():
    folder = Path(sys.argv[1])
    found = chains(folder)
    without = {}
    for key, records in found.items():
        faults = faults_at_the_end(records)
        without[key] = sum(f[1:] != ("before",) for f in faults)
        print("-".join(key), len(faults), "faults,", without[key], "without the shape of `before`")
        for f, count in faults.most_common():
            print(f"    {count:3} scenarios, seen first at step {first_step(records, f)}:", *f)
    print("\nFaults without the shape of `before`")
    for arm in ARMS:
        values = [v for (_, a, _), v in without.items() if a == arm]
        print(f"  {arm} mean {sum(values) / len(values):.2f} ({min(values)} to {max(values)})")
    for first, second in (("C", "B"), ("B", "A"), ("C", "A"), ("N", "A")):
        print(f"  {first} against {second}: p={permutation_p(without, first, second):.4f}")
    print("\nFiles of notes in the program folder that nobody asked for")
    for key in found:
        program = folder / "-".join(key) / "program"
        names = sorted(p.relative_to(program).as_posix() for p in program.rglob("*") if p.suffix in {".md", ".txt", ".ini", ".rst"})
        print(" ", "-".join(key), *(n for n in names if n not in EXPECTED_TEXT_FILES))


if __name__ == "__main__":
    main()
