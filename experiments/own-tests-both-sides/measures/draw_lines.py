"""
Draws the lines that are checked by hand: ``python measures/draw_lines.py <pages> <lines.json>``.
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

SEED = 20261225
"""
Fixed before the held-out pages were drawn from.
"""

DIFFERING = 30
"""
How many *Different* and *Raised before* lines are checked, all when there are fewer.
"""

ALL = 66
"""
How many lines are checked together.
"""

if __name__ == "__main__":
    pages, output = map(Path, sys.argv[1:])
    differing, others = [], []
    for path in sorted(pages.glob("*.json"), key=lambda one: int(one.stem)):
        for test in json.loads(path.read_text(encoding="utf-8"))["tests"]:
            line = {"pull_request": int(path.stem), **test}
            is_differing = test["label"] in ("Different", "Raised before")
            (differing if is_differing else others).append(line)
    draw = random.Random(SEED)
    drawn = draw.sample(differing, min(DIFFERING, len(differing)))
    drawn += draw.sample(others, ALL - len(drawn))
    output.write_text(json.dumps(drawn, indent=1, ensure_ascii=False), encoding="utf-8")
    print(len(differing), "differing,", len(others), "others,", len(drawn), "drawn")
