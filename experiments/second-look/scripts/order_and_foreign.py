"""Puts the drawn pull requests in the order of the runs and gives each the comments that serve as the test of luck.

Usage: order_and_foreign.py CHOSEN_FILE ORDER_FILE JUDGEMENTS_FOLDER CASES_FILE FOREIGN_FILE PUBLIC_FILE

After every four pull requests of public projects comes one of this repository, each kind in the order drawn, so that a cut leaves the
same mixture. ``PUBLIC_FILE`` holds no text of a comment and no name.
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

from choose_pull_requests import key_of
from select_pull_requests import OWN, SEED


def main() -> None:
    """Writes the three files."""
    chosen_file, order_file, folder, cases_file, foreign_file, public_file = map(
        Path, sys.argv[1:7]
    )
    chosen = json.loads(chosen_file.read_text(encoding="utf-8"))
    own = [case for case in chosen if case["repository"] == OWN]
    others = [case for case in chosen if case["repository"] != OWN]
    ordered = []
    while own or others:
        ordered += others[:4] + own[:1]
        others, own = others[4:], own[1:]
    for place, case in enumerate(ordered, 1):
        case["place"] = place
    read = json.loads(order_file.read_text(encoding="utf-8"))
    pool: dict[str, list[dict]] = {}
    for case in read["order"]:
        judgement = folder / f"{key_of(case)}.json"
        if not judgement.exists():
            continue
        verdicts = {one["comment_id"]: one for one in json.loads(judgement.read_text(encoding="utf-8"))["comments"]}  # fmt: skip
        for comment in case["comments"]:
            verdict = verdicts.get(comment["comment_id"])
            if verdict and verdict["asks"] and verdict["outcome"] in ("asked", "differently"):  # fmt: skip
                pool.setdefault(case["repository"], []).append(comment | {"point": verdict["point"], "from": key_of(case)})  # fmt: skip
    foreign = {}
    for case in ordered:
        fitting = [one for one in pool[case["repository"]] if one["from"] != case["key"]]  # fmt: skip
        wanted = min(len(case["comments"]), len(fitting))
        foreign[case["key"]] = random.Random(f"{SEED}{case['key']}").sample(fitting, wanted)  # fmt: skip
    public = [
        {name: case[name] for name in ("place", "key", "repository", "number", "base", "start", "merge", "first_commit", "after_training", "first_comment", "title", "added_python", "files", "new")}
        | {"comments": [{name: one[name] for name in ("comment_id", "path", "outcome", "group", "point")} for one in case["comments"]],
           "foreign": [one["comment_id"] for one in foreign[case["key"]]]}
        for case in ordered
    ]  # fmt: skip
    cases_file.write_text(json.dumps(ordered), encoding="utf-8")
    foreign_file.write_text(json.dumps(foreign), encoding="utf-8")
    public_file.write_text(json.dumps({"funnel": read["funnel"], "pull_requests": public}, indent=1), encoding="utf-8")  # fmt: skip
    for case in ordered:
        print(case["place"], case["key"], len(case["comments"]), len(foreign[case["key"]]))  # fmt: skip


if __name__ == "__main__":
    main()
