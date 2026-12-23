"""Goes down the seeded order and keeps pull requests with at least two comments that led to a change.

Usage: choose_pull_requests.py ORDER_FILE CLONES CHOSEN_FILE JUDGEMENTS_FOLDER SKIPPED_NUMBERS_FILE

``SKIPPED_NUMBERS_FILE`` names the pilot cases, which are never drawn. The model is read from ``ARM_MODEL``.
"""

from __future__ import annotations

import json
import os
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from headless_agent import HERE, run
from select_pull_requests import OWN, git
from texts import difference

MOST_OF_A_PROJECT = 4
"""The most pull requests of one public project."""

WANTED = 24
"""How many pull requests of the public projects are taken."""

WANTED_OWN = 6
"""How many of this repository."""

FEWEST_COMMENTS = 2
"""How many comments must have led to a change."""

SCHEMA = {
    "type": "object",
    "required": ["comments"],
    "properties": {
        "comments": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["number", "asks", "outcome", "group", "point"],
                "properties": {
                    "number": {"type": "integer"},
                    "asks": {"type": "boolean"},
                    "outcome": {"enum": ["asked", "differently", "none", "unclear"]},
                    "group": {"enum": ["rule", "exists or place", "other"]},
                    "point": {"type": "string"},
                },
            },
        }
    },
}
"""The form of the judgement."""


def key_of(case: dict) -> str:
    """:return: The short name of a pull request."""
    return f"{case['repository'].split('/')[1]}-{case['number']}"


def judged(case: dict, clones: Path, folder: Path) -> list[dict]:
    """:return: The comments of a pull request that led to a change."""
    target = folder / f"{key_of(case)}.json"
    clone = clones / case["repository"].replace("/", "_")
    if not target.exists():
        parts = []
        for number, comment in enumerate(case["comments"], 1):
            before = git(clone, "show", f"{comment['commit']}:{comment['path']}") or ""
            after = git(clone, "show", f"{case['merge']}:{comment['path']}") or ""
            replies = "\n".join(f"REPLY: {one[:400]}" for one in comment["replies"])
            hunk = "\n".join(comment["diff_hunk"].split("\n")[-12:])
            parts.append(
                f"## Comment {number}, on the last line of this piece of `{comment['path']}`\n{hunk}\n\nCOMMENT: "
                f"{comment['body'][:1500]}\n{replies}\n\nFROM THE COMMENTED TO THE MERGED VERSION\n"
                f"{difference(before, after, comment['line_text'], 7000)}"
            )
        prompt = (HERE.parent / "prompts" / "judge-change.md").read_text(
            encoding="utf-8"
        )
        answer = run(
            prompt.format(comments="\n\n".join(parts)),
            Path("/work/empty"),
            os.environ["ARM_MODEL"],
            schema=SCHEMA,
        )
        given = answer["answer"]["structured_output"]["comments"]
        kept = [
            {
                "comment_id": case["comments"][one["number"] - 1]["comment_id"],
                "asks": one["asks"],
                "outcome": one["outcome"],
                "group": one["group"],
                "point": one["point"],
            }
            for one in given
        ]
        target.write_text(
            json.dumps(
                {"dollars": answer["answer"]["total_cost_usd"], "comments": kept},
                indent=1,
            ),
            encoding="utf-8",
        )
    verdicts = {
        one["comment_id"]: one
        for one in json.loads(target.read_text(encoding="utf-8"))["comments"]
    }
    return [
        comment
        | {
            name: verdicts[comment["comment_id"]][name]
            for name in ("outcome", "group", "point")
        }
        for comment in case["comments"]
        if comment["comment_id"] in verdicts
        and verdicts[comment["comment_id"]]["asks"]
        and verdicts[comment["comment_id"]]["outcome"] in ("asked", "differently")
    ]


def main() -> None:
    """Writes the chosen pull requests with their comments."""
    order_file, clones, chosen_file, folder, skipped = map(Path, sys.argv[1:6])
    folder.mkdir(parents=True, exist_ok=True)
    Path("/work/empty").mkdir(parents=True, exist_ok=True)
    order = json.loads(order_file.read_text(encoding="utf-8"))["order"]
    pilots = set(json.loads(skipped.read_text(encoding="utf-8")))
    chosen, taken = [], Counter()
    waiting = [case for case in order if key_of(case) not in pilots]

    def open_places(case: dict) -> bool:
        """:return: Whether a pull request of this project may still be taken."""
        own = case["repository"] == OWN
        if own:
            return taken[OWN] < WANTED_OWN
        others = sum(taken.values()) - taken[OWN]
        return others < WANTED and taken[case["repository"]] < MOST_OF_A_PROJECT

    with ThreadPoolExecutor(2) as pool:
        while waiting:
            waiting = [case for case in waiting if open_places(case)]
            batch, waiting = waiting[:2], waiting[2:]
            for case, comments in zip(
                batch,
                pool.map(lambda one: judged(one, clones, folder), batch),
                strict=True,
            ):
                enough = len(comments) >= FEWEST_COMMENTS
                print(
                    key_of(case), len(case["comments"]), len(comments), case["after_training"], case["added_python"], flush=True,
                )  # fmt: skip
                if enough and open_places(case):
                    chosen.append(case | {"key": key_of(case), "comments": comments})
                    taken[case["repository"]] += 1
    chosen_file.write_text(json.dumps(chosen), encoding="utf-8")
    print(len(chosen), dict(taken))


if __name__ == "__main__":
    main()
