"""
Writes what the check by hand found for each drawn line: ``python measures/judge_lines.py``.

The output of plain pytest for each line is in ``results/lines-by-hand``; a line is wrong when
its label or the cause it states does not hold there. Every line not named here is right.
"""

from __future__ import annotations

import json
from pathlib import Path

RESULTS = Path(__file__).parents[1] / "results"
FALSE_DISAGREEMENT = (
    "The page says two runs after the change disagree. By hand the test passes every time: "
    "the tool's time limit cut one run off, and it took the missing result for another one."
)
WRONG = {
    (
        655,
        "test_a_refused_push_publishes_nothing_and_leaves_the_local_branches_alone",
    ): "The page says the test needs CHECKED_OUT_ELSEWHERE. Only a neighbour in its file does: "
    "with that name bound to None the test passes before the change too.",
}

if __name__ == "__main__":
    for name, target in (("lines", "lines-checked"), ("more-lines", "more-checked")):
        judged = []
        for line in json.loads((RESULTS / f"{name}.json").read_text(encoding="utf-8")):
            why = WRONG.get(
                (line["pull_request"], line["test"].rpartition("::")[2]), ""
            )
            if line["reason"].startswith("Two runs on the code after"):
                why = FALSE_DISAGREEMENT
            judged.append(
                {
                    **{key: line[key] for key in ("pull_request", "test", "label")},
                    "case": line["case"],
                    "right": not why,
                    "why_wrong": why,
                }
            )
        (RESULTS / f"{target}.json").write_text(
            json.dumps({"lines": judged}, indent=1), encoding="utf-8"
        )
        print(target, sum(one["right"] for one in judged), "of", len(judged), "right")
