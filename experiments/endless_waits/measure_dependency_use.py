"""
Measures how many declared dependencies the later pull request used (H3), the same for
random pairs nobody declared (H5), and draws the sample to read by hand (H4).

Run from the repository's root::

    .venv/bin/python experiments/endless_waits/measure_dependency_use.py CLONE [WORD...]

``CLONE`` is a full clone of basstler with its ``claude/personal-notes`` branch; an
item whose name holds one of the words is left out of the files by name.
"""

from __future__ import annotations

import random
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from declared_pairs import DeclaredPairs, PullRequestPair
from plan_history import NotesHistory
from public_files import DATA, PublicFiles
from pull_requests import PullRequestListing

from basstler.git.commands import GitCommandRunner
from basstler.plan.waits.dependency_use import DependencyUse, MergedChange

SEED = 20261223
"""
The seed the hypotheses name for every random draw.
"""

# %% the measurement


@dataclass(frozen=True, kw_only=True)
class UseMeasurement:
    """
    Which merged pull request used which.
    """

    git: GitCommandRunner
    """
    The clone.
    """

    listing: PullRequestListing
    """
    The pull requests of basstler.
    """

    changes: dict[int, MergedChange] = field(default_factory=dict)
    """
    The changes read so far, by pull request number.
    """

    def change_of(self, *, number: int) -> MergedChange:
        """
        :param number: A merged pull request.
        :return: What it brought.
        """
        return self.changes.setdefault(
            number,
            MergedChange(
                git=self.git,
                merge_commit=self.listing.by_number[number].merge_commit_sha,
            ),
        )

    def measured(self, *, pair: PullRequestPair) -> dict[str, Any]:
        """
        :param pair: Two merged pull requests.
        :return: What the later one took from the earlier, as one JSON object.
        """
        use = DependencyUse.between(
            earlier=self.change_of(number=pair.earlier),
            later=self.change_of(number=pair.later),
        )
        return (
            asdict(pair)
            | {"is_direct": use.is_direct, "is_absent": use.is_absent}
            | asdict(use)
        )

    def random_pairs(
        self, *, excluded: set[PullRequestPair], count: int
    ) -> list[PullRequestPair]:
        """
        :param excluded: The declared pairs.
        :param count: How many to draw.
        :return: Pairs of merged pull requests none of which declared the other.
        """
        numbers = [entry.number for entry in self.listing.merged]
        candidates = [
            pair
            for position, later in enumerate(numbers)
            for earlier in numbers[:position]
            if (pair := PullRequestPair(later=later, earlier=earlier)) not in excluded
        ]
        return sorted(random.Random(SEED).sample(candidates, count))


# %% the script


def main() -> None:
    """
    Measure every declared pair, then twice as many random ones.
    """
    files = PublicFiles(withheld_words=tuple(sys.argv[2:]))
    git = GitCommandRunner(working_directory=Path(sys.argv[1]))
    listing = PullRequestListing.from_file(path=DATA / "pull_requests.json")
    declared = DeclaredPairs(
        items=NotesHistory(git=git, reference="origin/claude/personal-notes").items,
        listing=listing,
    )
    pairs = sorted(declared.pairs)
    measurement = UseMeasurement(git=git, listing=listing)
    files.write_data(
        name="declared_uses.json",
        texts=declared.items,
        content={
            "standings": dict(declared.standings),
            "sample": [
                asdict(pair) for pair in sorted(random.Random(SEED).sample(pairs, 20))
            ],
            "pairs": [
                measurement.measured(pair=pair) | {"items": declared.pairs[pair]}
                for pair in pairs
            ],
        },
    )
    files.write_data(
        name="random_uses.json",
        content=[
            measurement.measured(pair=pair)
            for pair in measurement.random_pairs(
                excluded=set(pairs), count=2 * len(pairs)
            )
        ],
    )


if __name__ == "__main__":
    main()
