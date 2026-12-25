"""
Draw the self-corrections and write what the two readers see.

``python readers.py <output of collect.py> <results folder>``
"""

from __future__ import annotations

import json
import random
import sys
from collections import Counter
from pathlib import Path

from basstler.code_rules.rule import Section
from basstler.code_rules.rules import code_quality, project
from basstler.text_file import TextFile

SEED = 20261225
"""
The seed of every draw.
"""

if __name__ == "__main__":
    pool = [
        json.loads(it)
        for it in TextFile(path=Path(sys.argv[1])).read().split("\n")
        if it
    ]
    results, here = Path(sys.argv[2]), Path(__file__).parent

    # %% the rules, which stand in the sections of the two imported modules

    rules = [
        {
            "number": number,
            "name": rule._name_,
            "section": section.title,
            "statement": " ".join(
                [rule.statement, *(f"- {it}" for it in rule.details)]
            ),
            "has_checker": rule.checker is not None,
        }
        for number, (section, rule) in enumerate(
            (
                (section, rule)
                for module in (code_quality, project)
                for section in Section.__subclasses__()
                if section.__module__ == module.__name__
                for rule in section
            ),
            1,
        )
    ]
    TextFile(path=results / "rules.json").write(text=json.dumps(rules, indent=1))
    TextFile(path=results / "reader_system_prompt.md").write(
        text=TextFile(path=here / "reader_instructions.md").read()
        + "\n".join(
            f"{it['number']}. ({it['section']}) {it['statement']}" for it in rules
        )
    )

    # %% the draw

    counted = [it for it in pool if it["same_change_count"] <= 20]
    random.Random(SEED).shuffle(counted)
    taken: Counter[str] = Counter()
    sample = []
    for correction in counted:
        if taken[correction["merge"]] < 4 and len(sample) < 200:
            taken[correction["merge"]] += 1
            sample.append({"name": f"drawn-{len(sample) + 1}", **correction})
    mass = [it for it in pool if it["same_change_count"] > 20]
    TextFile(path=results / "sample.json").write(text=json.dumps(sample, indent=1))
    TextFile(path=results / "pool.json").write(
        text=json.dumps(
            {
                "self_corrections": len(pool),
                "in_mass_commits": len(mass),
                "mass_commits": sorted(
                    {(it["commit"], it["same_change_count"]) for it in mass}
                ),
                "lines": sum(len(it["lines"]) for it in pool),
                "pull_requests_with_one": len({it["merge"] for it in pool}),
                "pull_requests_counted": len({it["merge"] for it in counted}),
                "pull_requests_drawn": len(taken),
            },
            indent=1,
        )
    )

    # %% the prompts

    items = sample + json.loads(TextFile(path=here / "planted.json").read())
    for reader in (1, 2):
        folder = results / f"reader_{reader}"
        folder.mkdir(exist_ok=True)
        order = random.Random(reader).sample(items, len(items))
        TextFile(path=folder / "order.json").write(
            text=json.dumps([it["name"] for it in order])
        )
        for start in range(0, len(order), 30):
            TextFile(path=folder / f"{start // 30 + 1}_prompt.md").write(
                text="\n\n".join(
                    f"## Change {number}\n\nCommit message:\n\n{it['message'].strip()}\n\n"
                    f"File: `{it['path']}`\n\n```diff\n{it['excerpt']}\n```"
                    for number, it in enumerate(order[start : start + 30], 1)
                )
            )
