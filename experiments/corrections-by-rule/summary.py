"""
Count what the checkers main has report on the drawn corrections, and what the
prototypes find.

``python summary.py <results folder> <output of existing.sh>`` prints both as JSON.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

from counts import Readings
from prototypes import PROTOTYPES

if __name__ == "__main__":
    results, existing = Path(sys.argv[1]), Path(sys.argv[2])
    readings = Readings(results=results, question="reader")

    # %% the checkers main has

    caught: dict[str, list[str]] = {}
    ended: Counter[str] = Counter()
    for item in readings.read(name="sample.json"):
        lines = (existing / f"{item['name']}.txt").read_bytes().decode().splitlines()
        ended.update(it for it in lines if " ended with " in it)
        caught[item["name"]] = [
            it
            for it in lines
            for _, found, rest in [it.partition(f"{item['path']}:")]
            if found and int(rest.partition(":")[0]) in item["lines"]
        ]

    # %% the prototypes

    behind = {
        it["rule"]: it["corrections"] for it in readings.counts(both=True)["rules"]
    }
    prototypes = {}
    for rule in PROTOTYPES:
        for kind in ("fixed", "whole"):
            places = readings.read(name=f"places/{rule}-{kind}/places.json")
            answers = readings.read(name=f"places/{rule}-{kind}/1_answer.txt")
            judged = Counter(
                f"{'reported' if is_reported else 'not reported'}, "
                f"{'breaks' if answer['breaks'] else 'keeps'} the rule"
                for (_, is_reported), answer in zip(
                    places["judged"], answers, strict=True
                )
            )
            right = judged["reported, breaks the rule"]
            reported = right + judged["reported, keeps the rule"]
            found = [it for it in behind[rule] if it in places["reported"]]
            prototypes[f"{rule}-{kind}"] = {
                "right_interval": readings.share_interval(hits=right, places=reported),
                "found_interval": readings.share_interval(
                    hits=len(found), places=len(behind[rule])
                ),
                "found": found,
                "of": behind[rule],
                "reports": len(places["reported"]),
                "judged": judged,
            }
    print(
        json.dumps(
            {
                "caught": {
                    checker: [
                        name
                        for name, found in caught.items()
                        if any(it.startswith(checker) for it in found)
                    ]
                    for checker in ("code-rules", "ruff", "krrood", "")
                },
                "caught_with_a_rule_behind": {
                    name: caught[name] for names in behind.values() for name in names
                },
                "ended": ended,
                "reports": caught,
                "prototypes": prototypes,
            },
            indent=1,
        )
    )
