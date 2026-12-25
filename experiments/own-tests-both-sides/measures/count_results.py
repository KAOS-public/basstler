"""
Computes every number of the report from the stored results: ``python measures/count_results.py``.

Its control is a made-up table with known answers, checked first.
"""

from __future__ import annotations

import json
import math
import statistics
import sys
from collections import Counter
from pathlib import Path

RESULTS = Path(__file__).parents[1] / "results"
ORDER = json.loads((RESULTS.parent / "held-out.json").read_text(encoding="utf-8"))[
    "order"
]
WAYS = {"plain": "a", "values": "b"}
USEFUL = "tells something true and useful that I had not seen"


def interval(found: int, all_of: int) -> str:
    """
    :return: A share with its 95% interval after Wilson.
    """
    if not all_of:
        return "none"
    z = 1.959964
    share = found / all_of
    middle = share + z * z / (2 * all_of)
    spread = z * math.sqrt(share * (1 - share) / all_of + (z / (2 * all_of)) ** 2)
    low, high = ((middle + sign * spread) / (1 + z * z / all_of) for sign in (-1, 1))
    return f"{found} of {all_of}, {share:.0%} ({max(low, 0):.0%} to {min(high, 1):.0%})"


def read(path: Path) -> dict:
    """
    :return: A stored JSON document, empty when there is none.
    """
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def verdict_of(reader: Path) -> str:
    """
    :return: ``useful``, ``misleads`` or ``nothing new``, by the rule in ``readers/README.md``.
    """
    said, checked = read(reader / "verdict.json"), read(reader / "check.json")
    if checked["misleads"] or (
        said["verdict"] == "misleads" and checked["claim_is_true"]
    ):
        return "misleads"
    confirmed = (
        checked["claim_is_true"]
        and checked["is_on_the_page"]
        and not checked["was_already_in_answer"]
        and checked["useful"]
    )
    return "useful" if said["verdict"] == USEFUL and confirmed else "nothing new"


def main() -> None:
    """
    Print the numbers of both ways.
    """
    checked = {
        (line["pull_request"], line["test"]): line["right"]
        for line in read(RESULTS / "lines-checked.json").get("lines", [])
    }
    for way, letter in WAYS.items():
        pages = {number: read(RESULTS / way / f"{number}.json") for number in ORDER}
        labels = Counter(
            test["label"] for page in pages.values() for test in page.get("tests", [])
        )
        showing = [
            number
            for number, page in pages.items()
            if any(
                test["label"] in ("Different", "Raised before")
                and checked.get((number, test["test"])) is not False
                for test in page.get("tests", [])
            )
        ]
        times = [
            json.loads(line)
            for line in (RESULTS / way / "times.jsonl")
            .read_text(encoding="utf-8")
            .splitlines()
        ]
        seconds = sorted(
            page["run_seconds"] for page in pages.values() if "run_seconds" in page
        )
        print(f"== {way}")
        print("labels", dict(labels))
        print("1. something to show:", interval(len(showing), len(ORDER)), showing)
        print("crashed:", [one["pull_request"] for one in times if one["exit_code"]])
        print(
            "4. seconds, installing aside: median",
            statistics.median(seconds),
            "| under 120:",
            interval(sum(one < 120 for one in seconds), len(ORDER)),
            "| under 300:",
            interval(sum(one < 300 for one in seconds), len(ORDER)),
            "| load beside it:",
            statistics.median(one["load_before"] for one in times),
        )
        readers = {
            number: RESULTS / "readers" / f"{number}-{letter}" for number in ORDER
        }
        said = Counter(
            read(path / "verdict.json").get("verdict", "no page")
            for path in readers.values()
        )
        print("5. readers said:", dict(said))
        found = {
            number: verdict_of(path)
            for number, path in readers.items()
            if (path / "check.json").is_file()
        }
        for word in ("useful", "misleads", "nothing new"):
            numbers = [number for number, one in found.items() if one == word]
            print(f"5. {word}:", interval(len(numbers), len(ORDER)), numbers)
    lines = read(RESULTS / "lines-checked.json").get("lines", [])
    differing = [
        line for line in lines if line["label"] in ("Different", "Raised before")
    ]
    print("== lines checked by hand")
    for name, some in (("all", lines), ("Different and Raised before", differing)):
        print(f"2. {name}:", interval(sum(line["right"] for line in some), len(some)))


if __name__ == "__main__":
    if interval(8, 10) != "8 of 10, 80% (49% to 94%)":
        sys.exit(f"The control failed: {interval(8, 10)}")
    print("control: 8 of 10 gives", interval(8, 10))
    main()
