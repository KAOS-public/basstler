"""Draw the counted cases: pilot cases and dropped ones out, at most 8 per project, 40 in a random order, 20 harmless partners.

usage: draw_cases.py SELECTED.json PILOT.json DROPPED.json OUT.json
"""

import collections
import json
import random
import re
import sys

selected, pilot, dropped, out = [json.load(open(p)) for p in sys.argv[1:4]] + [sys.argv[4]]
gone = {c["change"] for c in pilot} | {c.get("partner of") for c in pilot}
faulty = [c for c in selected if c["kind"] == "faulty" and c["change"] not in gone and c["key"] not in dropped]
random.Random("alarm").shuffle(faulty)
taken, counted = collections.Counter(), []
for case in faulty:
    if taken[case["project"]] < 8 and len(counted) < 40:
        taken[case["project"]] += 1
        counted.append(case | {"order": len(counted) + 1})
partners = [c for c in selected if c["kind"] == "harmless" and c["change"] not in gone and c["partner of"] in {c["change"] for c in counted}]
harmless = random.Random("harmless").sample(partners, min(20, len(partners)))
text = json.dumps(counted + harmless, indent=1)
text = re.sub(r"(?i)(\\n)*(co-authored-by|signed-off-by|claude-session|reported-by|reviewed-by): .*?(?=\\n|\",?\n)", "", text)
text = re.sub(r"(?i)(?<=\\n)(?:(?!\\n|\",?\n).)*claude-(?:(?!\\n|\",?\n).)*", "", text)
open(out, "w").write(re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "<address>", text))
print("faulty", len(counted), dict(taken), "of", len(faulty), "harmless", len(harmless))
