"""
Draws at random the claims checked by hand, with what a checker needs to judge each.

Usage: python experiments/claims-from-runs/draw.py [all]

Without ``all``, only of the bug pull requests, which are measured first.

.. note:: A file already holding verdicts is left alone.
"""

from __future__ import annotations

import json
import random
import sys
from collections.abc import Iterator
from enum import StrEnum

from basstler.claims.breaks import BreakChoice
from basstler.claims.document import BreakVerdict, TestClaimKind
from basstler.text_file import TextFile

from sample import EXPERIMENT, SEED, Group, SampledPullRequest

DRAWN = 30
"""
How many claims of each kind are checked, or all when there are fewer.
"""


class CheckedClaims(StrEnum):
    """
    The kinds of claims checked, by the file holding their verdicts.
    """

    FIXED = "checks-fixed.json"
    """
    Tests said to show a fix.
    """

    NOT_HELD = "checks-not-held.json"
    """
    Breaks of the chosen way that nothing noticed.
    """

    NOT_HELD_IN_BUG = "checks-not-held-bug.json"
    """
    The same of the bug pull requests, reported beside the measure.
    """

    NOT_HELD_BY_USUAL = "checks-not-held-usual.json"
    """
    Breaks only the usual way makes that nothing noticed.
    """


def documents(*groups: Group, suffix: str = "") -> Iterator[tuple[dict, dict]]:
    """
    :return: Each measured pull request of *groups* and its claims.
    """
    for group in groups:
        for pull_request in SampledPullRequest.of_group(group=group):
            name = f"results/{group}/{pull_request.number}{suffix}.json"
            path = EXPERIMENT / name
            about = {
                "number": pull_request.number,
                "group": group.value,
                "base": pull_request.base,
                "head": pull_request.head,
            }
            if path.exists():
                yield about, json.loads(TextFile(path=path).read())


def fixed_claims() -> Iterator[dict]:
    """
    :return: Every test said to show a fix.
    """
    for about, document in documents(Group.HELD_OUT, Group.BUG):
        for claim in document["tests"]:
            if claim["kind"] == TestClaimKind.FIXED:
                yield {
                    **about,
                    **{
                        name: claim[name]
                        for name in ("test", "change", "assertion", "failing_value")
                    },
                }


def unnoticed_breaks(
    *, of_chosen_way: bool, group: Group = Group.HELD_OUT
) -> Iterator[dict]:
    """
    :return: Every break nothing noticed that the chosen way makes, or that it does not.
    """
    for about, document in documents(group, suffix="-both"):
        for function in document["functions"]:
            for one in function["breaks"]:
                is_chosen = BreakChoice.CHOSEN.value in one["ways"]
                if one["verdict"] == BreakVerdict.UNNOTICED and (
                    is_chosen is of_chosen_way
                ):
                    yield {
                        **about,
                        **{
                            name: one[name]
                            for name in ("path", "function", "line", "kind", "diff")
                        },
                    }


def write_draw(*, name: CheckedClaims, claims: list[dict]) -> None:
    """
    Write the claims of one kind drawn, without verdicts, unless they are there.
    """
    path = EXPERIMENT / "data" / name
    if path.exists():
        return
    drawn = random.Random(SEED).sample(claims, min(len(claims), DRAWN))
    rows = [{"id": place, **one} for place, one in enumerate(drawn, start=1)]
    TextFile(path=path).write(
        text=json.dumps({"out_of": len(claims), "claims": rows}, indent=1) + "\n"
    )


def main() -> None:
    """
    Draw every kind.
    """
    write_draw(
        name=CheckedClaims.NOT_HELD_IN_BUG,
        claims=list(unnoticed_breaks(of_chosen_way=True, group=Group.BUG)),
    )
    if "all" not in sys.argv:
        return
    write_draw(name=CheckedClaims.FIXED, claims=list(fixed_claims()))
    write_draw(
        name=CheckedClaims.NOT_HELD, claims=list(unnoticed_breaks(of_chosen_way=True))
    )
    write_draw(
        name=CheckedClaims.NOT_HELD_BY_USUAL,
        claims=list(unnoticed_breaks(of_chosen_way=False)),
    )


if __name__ == "__main__":
    main()
