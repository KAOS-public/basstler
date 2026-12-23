"""
Measures what the first round left out: the declared pairs a plan dropped before the
earlier one merged (H3), and undeclared pairs merged close together (H5).

Run from the repository's root::

    .venv/bin/python experiments/endless_waits/measure_left_out_pairs.py CLONE

``CLONE`` is a full clone holding the notes' commit the first round read.
"""

from __future__ import annotations

import random
import sys
from datetime import timedelta
from pathlib import Path

from declared_pairs import DeclaredPairs, PullRequestPair
from measure_dependency_use import SEED, UseMeasurement
from plan_history import NotesHistory
from public_files import DATA, PublicFiles
from pull_requests import PullRequestListing

from basstler.git.commands import GitCommandRunner

NOTES_COMMIT = "61c6d349"
"""
The commit of the notes branch the first round read.
"""

LONGEST_GAP = timedelta(days=1.5)
"""
How far apart two undeclared pull requests may have merged, about as far as declared
ones usually did.
"""

UNDECLARED_PAIR_COUNT = 40
"""
How many undeclared pairs to draw.
"""


def pairs_merged_close_together(
    *, listing: PullRequestListing, excluded: set[PullRequestPair]
) -> list[PullRequestPair]:
    """
    :param listing: The pull requests of basstler.
    :param excluded: The declared pairs.
    :return: Pairs drawn from those that merged within :data:`LONGEST_GAP` of each other
        and never declared one another.
    """
    merged = listing.merged
    candidates = [
        pair
        for position, later in enumerate(merged)
        for earlier in merged[:position]
        if later.merged_at - earlier.merged_at < LONGEST_GAP
        and (pair := PullRequestPair(later=later.number, earlier=earlier.number))
        not in excluded
    ]
    return sorted(random.Random(SEED).sample(candidates, UNDECLARED_PAIR_COUNT))


def main() -> None:
    """
    Measure the dropped pairs, then the close ones.
    """
    files = PublicFiles(withheld_words=())
    git = GitCommandRunner(working_directory=Path(sys.argv[1]))
    listing = PullRequestListing.from_file(path=DATA / "pull_requests.json")
    declared = DeclaredPairs(
        items=NotesHistory(git=git, reference=NOTES_COMMIT).items, listing=listing
    )
    measurement = UseMeasurement(git=git, listing=listing)
    files.write_data(
        name="withdrawn_uses.json",
        content=[
            measurement.measured(pair=pair)
            | {
                "days_from_opening_the_later_to_dropping": round(
                    (dropped_at - listing.by_number[pair.later].created_at)
                    / timedelta(days=1),
                    2,
                ),
                "later_merged_first": listing.by_number[pair.later].merged_at
                < listing.by_number[pair.earlier].merged_at,
            }
            for pair, dropped_at in sorted(declared.withdrawn_pairs.items())
        ],
    )
    files.write_data(
        name="close_uses.json",
        content=[
            measurement.measured(pair=pair)
            for pair in pairs_merged_close_together(
                listing=listing,
                excluded={*declared.pairs, *declared.withdrawn_pairs},
            )
        ],
    )


if __name__ == "__main__":
    main()
