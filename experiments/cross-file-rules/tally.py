"""
Counts what the readers answered and how often a rule met a reviewer's request.
"""

from __future__ import annotations

import json
import math
from collections import Counter
from pathlib import Path

from basstler.cross_file_rules.rules import CROSS_FILE_RULES
from basstler.text_file import TextFile

HERE = Path(__file__).parent
"""
The experiment's directory.
"""

WORTH = "worth changing"
"""
The answer that counts for the success number.
"""


def records(path: Path) -> list[dict]:
    """
    :param path: A file of JSON lines, fences around them allowed.
    :return: What each holds.
    """
    lines = TextFile(path).read().splitlines()
    return [json.loads(line) for line in lines if line.startswith("{")]


def interval(successes: int, trials: int) -> str:
    """
    :param successes: How many of the trials succeeded.
    :param trials: How many there were.
    :return: The range the true share lies in with 95% confidence, after Wilson.
    """
    z = 1.96
    share, scale = successes / trials, 1 + z * z / trials
    middle = share + z * z / (2 * trials)
    spread = z * math.sqrt(
        share * (1 - share) / trials + z * z / (4 * trials * trials)
    )
    low, high = (middle - spread) / scale, (middle + spread) / scale
    return f"{100 * max(low, 0):.0f}-{100 * min(high, 1):.0f}%"


def print_judgements() -> None:
    """
    Print each rule's answers in each repository, with the two readers' agreement.
    """
    for repository in ("basstler", "litestar"):
        for rule in CROSS_FILE_RULES:
            stem = HERE / "judgements" / repository
            first = records(stem / f"{rule}.reader1.jsonl")
            second = records(stem / f"{rule}.reader2.jsonl")
            hits = len(records(HERE / "hits" / repository / f"{rule}.jsonl"))
            answers = Counter(one["answer"] for one in first)
            others = Counter(one["answer"] for one in second)
            pairs = list(zip(first, second, strict=False))
            same = sum(a["answer"] == b["answer"] for a, b in pairs)
            same_worth = sum(
                (a["answer"] == WORTH) == (b["answer"] == WORTH) for a, b in pairs
            )
            worth, read = answers[WORTH], len(first)
            print(
                f"{repository:9} {rule:16} hits {hits:4}  worth {worth}/{read} "
                f"= {100 * worth / read:.0f}% ({interval(worth, read)})  "
                f"{dict(answers)}  second {others[WORTH]}/{len(second)}  "
                f"same answer {same}/{len(pairs)}, same on worth {same_worth}"
            )


def print_requests() -> None:
    """
    Print at how many places reviewers asked about each rule fired, and fell silent.
    """
    asked = records(HERE / "hits" / "review-comments.jsonl")
    for rule in sorted({one["rule"] for one in asked}):
        places = [one for one in asked if one["rule"] == rule]
        fired = [one for one in places if one["fires"]]
        silent = [one for one in fired if one["silent_after"]]
        print(
            f"{rule}: asked {len(places)}, fires {len(fired)}, then silent "
            f"{len(silent)} in {sorted({one['pull_request'] for one in silent})}"
        )


if __name__ == "__main__":
    print_judgements()
    print_requests()
