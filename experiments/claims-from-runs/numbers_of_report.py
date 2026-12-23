"""
Computes every number of the report from the results, the verdicts and the answers.

Usage: python experiments/claims-from-runs/numbers_of_report.py
"""

from __future__ import annotations

import json
import math
import statistics
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

from basstler.claims.breaks import BreakChoice
from basstler.claims.document import BreakVerdict, TestClaimKind
from basstler.text_file import TextFile

from draw import CheckedClaims, documents
from sample import EXPERIMENT, Group, SampledPullRequest

TRIED = (
    BreakVerdict.NOTICED,
    BreakVerdict.UNNOTICED,
    BreakVerdict.OLD_CODE_PASSES,
    BreakVerdict.UNSETTLED,
)
"""
The verdicts of breaks tests were run on.
"""

COPIES = 4
"""
How many breaks were tried at once.
"""

# %% shares


@dataclass(frozen=True, kw_only=True)
class Share:
    """
    How many of some have a property.
    """

    count: int
    """
    Those that have it.
    """

    total: int
    """
    All of them.
    """

    def __str__(self) -> str:
        """
        :return: The share with its 95% interval by Wilson.
        """
        if not self.total:
            return "0 of 0"
        low, high = self.interval
        return (
            f"{self.count} of {self.total} = {self.count / self.total:.0%} "
            f"(95%: {low:.0%} to {high:.0%})"
        )

    @property
    def interval(self) -> tuple[float, float]:
        """
        The bounds of the 95% interval.
        """
        z, total = 1.96, self.total
        share = self.count / total
        middle = share + z * z / (2 * total)
        spread = z * math.sqrt(
            share * (1 - share) / total + z * z / (4 * total * total)
        )
        scale = 1 + z * z / total
        return max((middle - spread) / scale, 0), min((middle + spread) / scale, 1)


# %% the measures


def kinds_of(*, document: dict) -> Counter[str]:
    """
    :return: How many tests a document gives each kind.
    """
    return Counter(claim["kind"] for claim in document["tests"])


def breaks_of(*, documents: Iterable[dict], way: BreakChoice) -> list[dict]:
    """
    :return: Every break one way makes.
    """
    return [
        one
        for document in documents
        for function in document["functions"]
        for one in function["breaks"]
        if way.value in one["ways"]
    ]


def print_first_measure() -> None:
    """
    Print the share of bug pull requests with a fix shown.
    """
    found = [
        (about["number"], kinds_of(document=one)) for about, one in documents(Group.BUG)
    ]
    fixed = [number for number, kinds in found if kinds[TestClaimKind.FIXED]]
    either = [
        number
        for number, kinds in found
        if kinds[TestClaimKind.FIXED] or kinds[TestClaimKind.CRASHED_BEFORE]
    ]
    print(
        "1. bug pull requests with a Fixed:", Share(count=len(fixed), total=len(found))
    )
    print("   Fixed or Crashed before:", Share(count=len(either), total=len(found)))
    for number, kinds in found:
        if number not in fixed:
            print(f"   none in #{number}: {dict(kinds)}")


def share_checked(*, name: CheckedClaims) -> Share:
    """
    :return: The share of the claims checked that are right.
    """
    path = EXPERIMENT / "data" / name
    if not path.exists():
        return Share(count=0, total=0)
    drawn = json.loads(TextFile(path=path).read())
    judged = [one for one in drawn["claims"] if "right" in one]
    return Share(count=sum(one["right"] for one in judged), total=len(judged))


def print_times() -> None:
    """
    Print how long a held-out pull request takes.
    """
    minutes = sorted(one["seconds"]["all"] / 60 for _, one in documents(Group.HELD_OUT))
    if minutes:
        print(
            f"4. minutes: median {statistics.median(minutes):.1f}, "
            f"{minutes[0]:.1f} to {minutes[-1]:.1f}, {len(minutes)} pull requests; "
            f"under 10: {sum(one < 10 for one in minutes)}"
        )


# %% the comparisons


def print_ways() -> None:
    """
    Print what each way of choosing finds, and how fast.
    """
    both = [one for _, one in documents(Group.HELD_OUT, suffix="-both")]
    real = {
        BreakChoice.CHOSEN: share_checked(name=CheckedClaims.NOT_HELD),
        BreakChoice.USUAL: share_checked(name=CheckedClaims.NOT_HELD_BY_USUAL),
    }
    chosen_share = real[BreakChoice.CHOSEN].count / max(
        real[BreakChoice.CHOSEN].total, 1
    )
    for way in BreakChoice:
        breaks = breaks_of(documents=both, way=way)
        tried = [one for one in breaks if one["verdict"] in TRIED]
        gaps = [one for one in tried if one["verdict"] == BreakVerdict.UNNOTICED]
        shared = [one for one in gaps if BreakChoice.CHOSEN.value in one["ways"]]
        own_share = real[way].count / max(real[way].total, 1)
        likely_real = len(shared) * chosen_share + (len(gaps) - len(shared)) * own_share
        minutes = sum(one["seconds"] for one in tried) / 60 / COPIES
        print(
            f"way {way.value}: {len(breaks)} breaks, {len(tried)} tried in "
            f"{minutes:.0f} minutes, {len(gaps)} not held "
            f"({len(shared)} the chosen way makes too), about {likely_real:.0f} real, "
            f"{likely_real / max(minutes, 0.01):.2f} real a minute"
        )


def print_reader() -> None:
    """
    Print how often the reader of the diff alone agrees with the runs.
    """
    answers_path = EXPERIMENT / "data/reader-answers.json"
    if not answers_path.exists():
        return
    answers = json.loads(TextFile(path=answers_path).read())
    asked = json.loads(TextFile(path=EXPERIMENT / "data/reader-questions.json").read())
    runs = {about["number"]: one for about, one in documents(Group.HELD_OUT)}
    tests: Counter[tuple[str, str]] = Counter()
    breaks: Counter[tuple[str, str]] = Counter()
    for sheet in asked:
        document = runs.get(sheet["number"])
        given = answers.get(str(sheet["number"]))
        if document is None or given is None:
            continue
        kinds = {one["test"]: one["kind"] for one in document["tests"]}
        verdicts = {
            (one["path"], one["line"], one["diff"]): one["verdict"]
            for function in document["functions"]
            for one in function["breaks"]
        }
        for name, test in sheet["tests"].items():
            tests[given["tests"].get(name, "none"), kinds.get(test, "no run")] += 1
        for name, one in sheet["breaks"].items():
            verdict = verdicts.get((one["path"], one["line"], one["diff"]), "no run")
            breaks[given["breaks"].get(name, "none"), verdict] += 1
    print("reader, tests (said, runs):", dict(tests))
    same = {
        "Fixed": ("Fixed", "Weakened"),
        "New": ("New",),
        "Crashed before": ("Crashed before",),
        "Kept": ("Kept", "Not touched"),
    }
    known = {
        pair: number
        for pair, number in tests.items()
        if pair[1] not in ("no run", "Unsettled", "Failing")
    }
    right = sum(n for (said, ran), n in known.items() if ran in same.get(said, ()))
    print("  right:", Share(count=right, total=sum(known.values())))
    print("reader, breaks (said, runs):", dict(breaks))
    settled = {p: n for p, n in breaks.items() if p[1] in ("Held", "Not held")}
    right = sum(n for (said, ran), n in settled.items() if said == ran)
    print("  right:", Share(count=right, total=sum(settled.values())))
    unnoticed = sum(n for (_, ran), n in settled.items() if ran == "Not held")
    print(
        "  of the unnoticed breaks, the reader named:",
        Share(count=settled.get(("Not held", "Not held"), 0), total=unnoticed),
    )


# %% all


def main() -> None:
    """
    Print every number.
    """
    for group in (Group.HELD_OUT, Group.BUG):
        found = list(documents(group))
        total: Counter[str] = Counter()
        for _, one in found:
            total += kinds_of(document=one)
        asked = len(SampledPullRequest.of_group(group=group))
        print(f"{group}: {len(found)} of {asked} measured; tests {dict(total)}")
        breaks = breaks_of(documents=[one for _, one in found], way=BreakChoice.CHOSEN)
        print("  breaks:", dict(Counter(one["verdict"] for one in breaks)))
    print_first_measure()
    print("2. Fixed claims right:", share_checked(name=CheckedClaims.FIXED))
    print("3. Not held breaks real:", share_checked(name=CheckedClaims.NOT_HELD))
    print(
        "   in the bug pull requests:",
        share_checked(name=CheckedClaims.NOT_HELD_IN_BUG),
    )
    print(
        "   by the usual way only:", share_checked(name=CheckedClaims.NOT_HELD_BY_USUAL)
    )
    print_times()
    print_ways()
    print_reader()


if __name__ == "__main__":
    main()
