"""Computes every number of the README and the page from the raw data of this folder.

Usage: analyse.py DATA_FOLDER

Writes ``results.json`` and prints the tables.
"""

from __future__ import annotations

import json
import random
import sys
from collections import Counter
from collections.abc import Callable, Iterable
from pathlib import Path

SEED = 20261224
"""The seed of the redraws."""

MOST_SECONDS = 1500
"""How long a run could take."""

REDRAWS = 10_000
"""How often whole pull requests are drawn again."""

GROUPS = ("rule", "exists or place", "other")
"""The groups of comments, as the protocol names them."""

VERDICTS = ("useful", "needless", "wrong")
"""The verdicts on an edit."""


# %% reading
def read_folder(folder: Path) -> dict[str, dict]:
    """:return: The files of a folder by name."""
    return {file.stem: json.loads(file.read_text(encoding="utf-8")) for file in sorted(folder.glob("*.json"))}  # fmt: skip


def lines_changed(edits: str) -> tuple[int, int]:
    """:return: The added and the removed lines of a difference."""
    lines = edits.splitlines()
    added = sum(one.startswith("+") and not one.startswith("+++ ") for one in lines)
    removed = sum(one.startswith("-") and not one.startswith("--- ") for one in lines)
    return added, removed


# %% arithmetic
def share(pairs: Iterable[tuple[int, int]]) -> float:
    """:return: The share of the hits in all, from pairs of hits and all."""
    pairs = list(pairs)
    whole = sum(all_ for _, all_ in pairs)
    return sum(hits for hits, _ in pairs) / whole if whole else 0.0


def interval(cases: list[str], value: Callable[[list[str]], float]) -> list[float]:
    """:return: The middle 95% of a value when whole pull requests are drawn again."""
    generator = random.Random(SEED)
    drawn = sorted(value(generator.choices(cases, k=len(cases))) for _ in range(REDRAWS))  # fmt: skip
    return [round(drawn[int(REDRAWS * 0.025)], 3), round(drawn[int(REDRAWS * 0.975)], 3)]  # fmt: skip


def middle(values: list[float]) -> float:
    """:return: The median."""
    ordered = sorted(values)
    half = len(ordered) // 2
    return round(ordered[half] if len(ordered) % 2 else (ordered[half - 1] + ordered[half]) / 2, 3)  # fmt: skip


# %% one arm
def arm_numbers(
    arm: str, cases: list[str], graded: dict, runs: dict, tests: dict, listed: dict
) -> dict:
    """:return: Every number of one arm over some pull requests."""
    met: dict[str, dict[int, str]] = {}
    foreign: Counter = Counter()
    for case in cases:
        points = graded[f"{case}-{arm}"]["points"]
        met[case] = {one["comment_id"]: one["met"] for one in points if one["own"]}
        foreign.update(one["met"] for one in points if not one["own"])

    def hits(case: str, wanted: tuple[str, ...]) -> tuple[int, int]:
        """:return: How many comments of a pull request are met, and of how many."""
        return sum(one in wanted for one in met[case].values()), len(met[case])

    answers = [runs[f"{case}-{arm}"]["answer"] for case in cases]
    paid = [one["total_cost_usd"] for one in answers if one]
    numbers = {
        "pull requests": len(cases),
        "comments": sum(len(one) for one in met.values()),
        "met": sum(hits(case, ("yes",))[0] for case in cases),
        "partly": sum(hits(case, ("partly",))[0] for case in cases),
        "share met": round(share(hits(case, ("yes",)) for case in cases), 3),
        "share met, interval": interval(cases, lambda drawn: share(hits(case, ("yes",)) for case in drawn)),
        "share met or partly": round(share(hits(case, ("yes", "partly")) for case in cases), 3),
        "share met, each pull request the same": round(sum(share([hits(case, ("yes",))]) for case in cases) / len(cases), 3),
        "pull requests with a met comment": sum(hits(case, ("yes",))[0] > 0 for case in cases),
        "luck": {"comments": foreign.total(), "met": foreign["yes"], "partly": foreign["partly"]},
        "groups": {
            group: [
                sum(met[case][one["comment_id"]] == "yes" for case in cases for one in listed[case]["comments"] if one["group"] == group),
                sum(one["group"] == group for case in cases for one in listed[case]["comments"]),
            ] for group in GROUPS
        },
        "dollars": round(sum(paid) / len(paid), 3) if paid else None,
        "runs without a price": len(cases) - len(paid),
        "runs stopped at the time limit": sum(runs[f"{case}-{arm}"]["seconds"] >= MOST_SECONDS for case in cases),
        "minutes": middle([runs[f"{case}-{arm}"]["seconds"] / 60 for case in cases]),
        "minutes, mean": round(sum(runs[f"{case}-{arm}"]["seconds"] for case in cases) / 60 / len(cases), 2),
    }  # fmt: skip
    if arm == "B":
        numbers["findings"] = sum(len(graded[f"{case}-B"]["entries"]) for case in cases)
        return numbers
    verdicts: dict[str, Counter] = {}
    every: Counter = Counter()
    kinds: Counter = Counter()
    for case in cases:
        grade = graded[f"{case}-{arm}"]
        used = {number for one in grade["points"] if one["own"] and one["met"] != "no" for number in one["by"]}  # fmt: skip
        others = [one for n, one in enumerate(grade["entries"], 1) if n not in used]
        verdicts[case] = Counter(one["verdict"] for one in others)
        every.update(one["verdict"] for one in grade["entries"])
        kinds.update(f"{one['kind']}, {one['verdict']}" for one in others)
    total = sum(verdicts.values(), Counter())
    changed = {case: lines_changed(runs[f"{case}-{arm}"]["edits"]) for case in cases}
    numbers |= {
        "edits": every.total(),
        "other edits": total.total(),
        "other edits by verdict": {one: total[one] for one in VERDICTS},
        "other edits by kind": dict(sorted(kinds.items())),
        "share needless or wrong": round(share((one["needless"] + one["wrong"], one.total()) for one in verdicts.values()), 3),
        "share needless or wrong, interval": interval(cases, lambda drawn: share((verdicts[case]["needless"] + verdicts[case]["wrong"], verdicts[case].total()) for case in drawn)),
        "pull requests with a wrong edit": sum(one["wrong"] > 0 for one in verdicts.values()),
        "pull requests left alone": sum(changed[case] == (0, 0) for case in cases),
        "lines added, median": middle([one[0] for one in changed.values()]),
        "lines removed, median": middle([one[1] for one in changed.values()]),
        "lines added": sum(one[0] for one in changed.values()),
        "lines removed": sum(one[1] for one in changed.values()),
    }  # fmt: skip
    tested = [case for case in cases if case in tests and tests[case]["before"]["passed"]]  # fmt: skip
    numbers["tests"] = {
        "pull requests with tests that ran": len(tested),
        "with a broken test": sum(bool(tests[case][arm]["broken"]) for case in tested),
        "with a new test that fails": sum(bool(tests[case][arm]["new and failing"]) for case in tested),
    }  # fmt: skip
    return numbers


def smaller_set(cases: list[str], met: Callable[[str, str], tuple[int, int]]) -> dict:
    """:return: The met comments of each arm over some pull requests, with the range of the shares.

    :param met: Gives the met comments of a run, and all, from a pull request and an arm.
    """
    numbers: dict = {"pull requests": len(cases)}
    for arm in "SR":
        pairs = [met(case, arm) for case in cases]
        numbers[arm] = [sum(one[0] for one in pairs), sum(one[1] for one in pairs), interval(cases, lambda drawn, arm=arm: share(met(case, arm) for case in drawn))]  # fmt: skip
    numbers["S minus R"] = interval(cases, lambda drawn: share(met(case, "S") for case in drawn) - share(met(case, "R") for case in drawn))  # fmt: skip
    return numbers


def main() -> None:
    """Writes the numbers over all complete pull requests and over parts of them."""
    data = Path(sys.argv[1])
    listed = {case["key"]: case for case in json.loads((data / "pull_requests.json").read_text(encoding="utf-8"))["pull_requests"]}  # fmt: skip
    graded, runs = read_folder(data / "grades"), read_folder(data / "runs")
    tests = read_folder(data / "tests")
    complete = [key for key in listed if all(f"{key}-{arm}" in graded for arm in "SR")]
    with_list = [key for key in complete if f"{key}-B" in graded]
    parts = {
        "all": complete,
        "with the list": with_list,
        "after training": [key for key in complete if listed[key]["after_training"]],
        "public projects": [key for key in complete if not key.startswith("basstler-")],
        "this repository": [key for key in complete if key.startswith("basstler-")],
    }
    results: dict = {"lines added by the pull requests, Python": sum(listed[key]["added_python"] for key in complete)}  # fmt: skip
    for name, cases in parts.items():
        arms = "SRB" if cases == with_list else "SR"
        results[name] = {
            arm: arm_numbers(arm, cases, graded, runs, tests, listed)
            for arm in arms
            if cases
        }

    def met(case: str, arm: str) -> tuple[int, int]:
        """:return: The met comments of a run, and all."""
        own = [one["met"] for one in graded[f"{case}-{arm}"]["points"] if one["own"]]
        return own.count("yes"), len(own)

    def advantage(cases: list[str]) -> float:
        """:return: How much larger the share of S is than that of R."""
        return share(met(case, "S") for case in cases) - share(met(case, "R") for case in cases)  # fmt: skip

    results["S minus R"] = {"difference": round(advantage(complete), 3), "interval": interval(complete, advantage)}  # fmt: skip

    def list_advantage(cases: list[str]) -> float:
        """:return: How much larger the share that B names is than the share R meets."""
        return share(met(case, "B") for case in cases) - share(met(case, "R") for case in cases)  # fmt: skip

    results["B minus R, same pull requests"] = {"difference": round(list_advantage(with_list), 3), "interval": interval(with_list, list_advantage)}  # fmt: skip
    results["each pull request"] = {
        case: {arm: "{} of {}".format(*met(case, arm)) for arm in "SRB" if f"{case}-{arm}" in graded}
        for case in complete
    }  # fmt: skip
    results["dollars of all runs with a price"] = round(sum(one["answer"]["total_cost_usd"] for one in runs.values() if one["answer"]), 2)  # fmt: skip
    results["dollars of the grading"] = round(sum(one["dollars"] for one in graded.values()), 2)  # fmt: skip
    found = json.loads((data / "after_judge.json").read_text(encoding="utf-8"))
    told = set(found["messages that tell of an earlier review"])
    hinted = told | set(found["weaker hints"])
    stopped = {case for case in complete if any(runs[f"{case}-{arm}"]["seconds"] >= MOST_SECONDS for arm in "SR")}  # fmt: skip
    results["leaving out pull requests"] = {
        name: smaller_set([case for case in complete if case not in left_out], met)
        for name, left_out in (
            ("whose messages tell of an earlier review", told),
            ("with any hint", hinted),
            ("with a stopped run", stopped),
        )
    }
    automatic = set(found["comments from an account that is an AI by its name"])
    for left_out, name in ((told, "whose messages tell of an earlier review"), (hinted, "with any hint")):  # fmt: skip
        pairs_of_list = [met(case, "B") for case in with_list if case not in left_out]  # fmt: skip
        results["leaving out pull requests"][name]["B"] = [sum(one[0] for one in pairs_of_list), sum(one[1] for one in pairs_of_list)]  # fmt: skip
    results["without the comments of an AI account"] = {
        arm: [
            sum(one["met"] == "yes" for one in points),
            len(points),
        ]
        for arm in "SRB"
        for points in [[one for case in complete if f"{case}-{arm}" in graded for one in graded[f"{case}-{arm}"]["points"] if one["own"] and one["comment_id"] not in automatic]]
    }  # fmt: skip
    results["tests removed or renamed by a run"] = {arm: sum(len(one[arm]["gone"]) for one in tests.values()) for arm in "SR"}  # fmt: skip
    results["new tests that fail"] = {arm: sum(len(one[arm]["new and failing"]) for one in tests.values()) for arm in "SR"}  # fmt: skip
    pairs = Counter()
    for case in complete:
        by_arm = [{one["comment_id"]: one["met"] == "yes" for one in graded[f"{case}-{arm}"]["points"] if one["own"]} for arm in "SR"]  # fmt: skip
        pairs.update((by_arm[0][one], by_arm[1][one]) for one in by_arm[0])
    results["met by"] = {"both": pairs[True, True], "only S": pairs[True, False], "only R": pairs[False, True], "neither": pairs[False, False]}  # fmt: skip
    (data / "results.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    print(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()
