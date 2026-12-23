"""
Measures whether the plan's text alone tells which dependencies go unused (H6): the best
of a few simple rules on the older half of the pairs, tried on the newer half.

Run from the repository's root, after ``measure_dependency_use.py``::

    .venv/bin/python experiments/endless_waits/measure_prediction.py CLONE

``CLONE`` is a full clone of basstler with its ``claude/personal-notes`` branch.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

from declared_pairs import DeclaredPairs, PullRequestPair
from plan_history import ItemVersion, NotesHistory
from public_files import DATA, PublicFiles
from pull_requests import PullRequestListing

from basstler.git.commands import GitCommandRunner
from basstler.plan.model import ManifestKey
from basstler.text_file import TextFile

# %% what a plan says of a dependency before the work starts


class GuessRule(StrEnum):
    """
    The signs that a declared dependency will go unused.
    """

    OTHER_PLAN = "the two items are in different plans"
    """
    A dependency across plans.
    """

    OTHER_TRACK = "the two items are in different tracks"
    """
    A dependency across tracks, plans included.
    """

    NOT_NAMED = "the item's text names neither the dependency nor its pull request"
    """
    Nothing written says why it is there.
    """

    ONE_OF_SEVERAL = "the item declares several dependencies"
    """
    One entry of a longer list.
    """

    OTHER_PLAN_AND_NOT_NAMED = "in different plans, and not named"
    """
    :attr:`OTHER_PLAN` and :attr:`NOT_NAMED` together.
    """


@dataclass(frozen=True, kw_only=True)
class DeclaredDependency:
    """
    One measured dependency as the plans stood before the later item had a pull request.
    """

    item: ItemVersion
    """
    The item declaring it.
    """

    awaited: ItemVersion
    """
    The item it names.
    """

    pair: PullRequestPair
    """
    The two pull requests.
    """

    @property
    def is_in_other_plan(self) -> bool:
        """
        Whether the two are in different plans.
        """
        return self.item.plan_id != self.awaited.plan_id

    @property
    def is_named(self) -> bool:
        """
        Whether the item's title or notes name what it depends on.
        """
        title = self.item.item.content[ManifestKey.TITLE.key]
        text = f"{title} {self.item.item.notes or ''}"
        return self.awaited.item.identifier in text or f"#{self.pair.earlier}" in text

    def matches(self, *, rule: GuessRule) -> bool:
        """
        :param rule: A sign.
        :return: Whether the dependency shows it.
        """
        match rule:
            case GuessRule.OTHER_PLAN:
                return self.is_in_other_plan
            case GuessRule.OTHER_TRACK:
                return self.is_in_other_plan or (
                    self.item.item.content[ManifestKey.TRACK.key]
                    != self.awaited.item.content[ManifestKey.TRACK.key]
                )
            case GuessRule.NOT_NAMED:
                return not self.is_named
            case GuessRule.ONE_OF_SEVERAL:
                return len(self.item.dependency_keys) > 1
            case GuessRule.OTHER_PLAN_AND_NOT_NAMED:
                return self.is_in_other_plan and not self.is_named


# %% how good a rule is


def score(
    *,
    rule: GuessRule,
    dependencies: list[DeclaredDependency],
    unused: set[PullRequestPair],
) -> dict[str, Any]:
    """
    :param rule: A sign.
    :param dependencies: The dependencies to try it on.
    :param unused: The pairs of which the later pull request used nothing.
    :return: Its precision and recall, ``None`` where there is nothing to divide by.
    """
    guessed = [each for each in dependencies if each.matches(rule=rule)]
    right = sum(each.pair in unused for each in guessed)
    actual = sum(each.pair in unused for each in dependencies)
    return {
        "rule": rule.value,
        "guessed": len(guessed),
        "right": right,
        "unused": actual,
        "of": len(dependencies),
        "precision": round(right / len(guessed), 2) if guessed else None,
        "recall": round(right / actual, 2) if actual else None,
    }


def main() -> None:
    """
    Choose a rule on the older half, try it on the newer.
    """
    git = GitCommandRunner(working_directory=Path(sys.argv[1]))
    listing = PullRequestListing.from_file(path=DATA / "pull_requests.json")
    declared = DeclaredPairs(
        items=NotesHistory(git=git, reference="origin/claude/personal-notes").items,
        listing=listing,
    )
    dependencies = [
        DeclaredDependency(
            item=declared.items[item].before_pull_request(dependency_key=awaited),
            awaited=declared.items[awaited].versions[0],
            pair=pair,
        )
        for pair, entries in declared.pairs.items()
        for item, awaited in entries
    ]
    dependencies.sort(
        key=lambda each: (listing.by_number[each.pair.later].created_at, each.item.key)
    )
    middle = len(dependencies) // 2
    measured = json.loads(TextFile(path=DATA / "declared_uses.json").read())["pairs"]
    results = {}
    for name, is_unused in (
        ("nothing connects the two", lambda entry: entry["is_absent"]),
        ("no name, definition or line", lambda entry: not entry["is_direct"]),
    ):
        unused = {
            PullRequestPair(later=entry["later"], earlier=entry["earlier"])
            for entry in measured
            if is_unused(entry)
        }
        older = [
            score(rule=rule, dependencies=dependencies[:middle], unused=unused)
            for rule in GuessRule
        ]
        best = max(
            older, key=lambda each: (each["precision"] or 0, each["recall"] or 0)
        )
        results[name] = {
            "older half": older,
            "chosen": best["rule"],
            "newer half": score(
                rule=GuessRule(best["rule"]),
                dependencies=dependencies[middle:],
                unused=unused,
            ),
        }
    PublicFiles(withheld_words=()).write_data(name="prediction.json", content=results)


if __name__ == "__main__":
    main()
