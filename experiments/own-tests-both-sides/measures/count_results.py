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
DIFFERING = ("Different", "Raised before")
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


def pages_of(way: str, repaired: bool) -> dict[int, dict]:
    """
    :return: The stored page of each held-out pull request; with *repaired*, #407 as it came
        out after the crash was repaired.
    """
    pages = {number: read(RESULTS / way / f"{number}.json") for number in ORDER}
    if repaired:
        pages[407] = read(RESULTS / "repaired-407" / way / "407.json")
    return pages


def count_pages(way: str, repaired: bool, lines: list[dict]) -> None:
    """
    Print measures 1 and 4 of one way; a pull request counts for measure 1 only with a line
    that the check by hand found right.
    """
    pages = pages_of(way, repaired)
    right = {(line["pull_request"], line["test"]) for line in lines if line["right"]}
    showing = [
        number
        for number, page in pages.items()
        if any(
            test["label"] in DIFFERING and (number, test["test"]) in right
            for test in page.get("tests", [])
        )
    ]
    labels = Counter(
        test["label"] for page in pages.values() for test in page.get("tests", [])
    )
    seconds = sorted(
        page["run_seconds"] for page in pages.values() if "run_seconds" in page
    )
    times = (RESULTS / way / "times.jsonl").read_text(encoding="utf-8").splitlines()
    loads = [json.loads(line)["load_before"] for line in times]
    print(f"== {way}, {'#407 repaired' if repaired else 'as frozen'}")
    print("labels", dict(labels))
    print("1. something correct to show:", interval(len(showing), len(ORDER)), showing)
    print("4. crashed:", [number for number, page in pages.items() if not page])
    print(
        "4. seconds, installing aside: median",
        statistics.median(seconds),
        "| under 120:",
        interval(sum(one < 120 for one in seconds), len(ORDER)),
        "| under 300:",
        interval(sum(one < 300 for one in seconds), len(ORDER)),
        "| load beside it, median:",
        statistics.median(loads),
        "| ran into the 240 s limit:",
        [number for number, page in pages.items() if page.get("run_seconds", 0) > 240],
    )
    if way == "values":
        with_values = [number for number, page in pages.items() if page.get("values")]
        print("pages with a changed value:", len(with_values), with_values)


def count_readers(letter: str) -> dict[int, str]:
    """
    Print measure 5 of one way.

    :return: What counts for each pull request.
    """
    readers = {number: RESULTS / "readers" / f"{number}-{letter}" for number in ORDER}
    said = Counter(read(path / "verdict.json")["verdict"] for path in readers.values())
    print("5. readers said, before the check:", dict(said))
    found = {number: verdict_of(path) for number, path in readers.items()}
    for word in ("useful", "misleads", "nothing new"):
        numbers = [number for number, one in found.items() if one == word]
        print(f"5. {word}:", interval(len(numbers), len(ORDER)), numbers)
    return found


def main() -> None:
    """
    Print the numbers of both ways.
    """
    drawn = read(RESULTS / "lines-checked.json")["lines"]
    more = read(RESULTS / "more-checked.json")["lines"]
    for way, letter in WAYS.items():
        if not (RESULTS / way / "times.jsonl").is_file():
            print(f"== {way}: its pages are not stored here")
            continue
        for repaired in (False, True):
            count_pages(way, repaired, drawn + more)
        count_readers(letter)
    print("== lines drawn with a seed and checked by hand")
    groups = {
        "all": drawn,
        "Different and Raised before": [
            line for line in drawn if line["label"] in DIFFERING
        ],
        "all others": [line for line in drawn if line["label"] not in DIFFERING],
        "Not known": [line for line in drawn if line["label"] == "Not known"],
    }
    for name, some in groups.items():
        print(f"2. {name}:", interval(sum(line["right"] for line in some), len(some)))
    values = read(RESULTS / "values-checked.json").get("values", [])
    print(
        "changed values confirmed:",
        interval(sum(one["confirmed"] for one in values), len(values)),
    )


if __name__ == "__main__":
    if interval(8, 10) != "8 of 10, 80% (49% to 94%)":
        sys.exit(f"The control failed: {interval(8, 10)}")
    print("control: 8 of 10 gives", interval(8, 10))
    main()
