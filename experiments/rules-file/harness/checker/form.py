"""Say whether checks.jsonl can be read. usage: form.py [file]"""

import json
import sys
from pathlib import Path


def read(text):
    """The checks that can be read, and what is wrong with the other lines."""
    good, bad, names = [], [], set()
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            check = json.loads(line)
            assert set(check) == {"name", "request", "rule", "calls", "expect"}, "has other keys than name, request, rule, calls, expect"
            assert isinstance(check["request"], int) and isinstance(check["rule"], str) and isinstance(check["name"], str), "has a part of the wrong type"
            assert isinstance(check["calls"], list) and isinstance(check["expect"], list), "calls and expect have to be lists"
            assert len(check["calls"]) == len(check["expect"]) > 0, "needs one answer for each call"
            assert check["name"] not in names, "has a name that is used twice"
        except (ValueError, AssertionError) as error:
            bad.append(f"line {number}: {error}")
        else:
            names.add(check["name"])
            good.append(check)
    return good, bad


if __name__ == "__main__":
    found, wrong = read(Path(sys.argv[1] if sys.argv[1:] else "checks.jsonl").read_text(encoding="utf-8"))
    print(len(found), "checks can be read", *wrong, sep="\n")
    sys.exit(bool(wrong))
