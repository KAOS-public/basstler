"""Count what noticed the false statements. usage: count_staleness.py STALENESS.json ..."""

import collections
import json
import sys

rows = [row for path in sys.argv[1:] for row in json.load(open(path))]
seen = collections.Counter()
for row in rows:
    check, tests = bool(row["false: check noticed"]), bool(row["false: tests noticed"])
    seen["false statements"] += 1
    seen["noticed by the check"] += check
    seen["noticed by the project's tests"] += tests
    seen["noticed by the check alone"] += check and not tests
    seen["noticed by the tests alone"] += tests and not check
    seen["noticed by neither"] += not check and not tests
    seen["statements the check could judge before"] += row["status before"] == "checked"
    seen["harmless rewrites flagged by the check"] += bool(row["harmless: check noticed"])
print(json.dumps(seen, indent=1))
