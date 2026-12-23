"""
Measures how long items waited for what they declared (H7), and what each finished wait
was spent on.

Run from the repository's root::

    .venv/bin/python experiments/endless_waits/measure_wait_lengths.py CLONE [WORD...]

``CLONE`` is a full clone of basstler with its ``claude/personal-notes`` branch; an
item whose name holds one of the words is left out of the file by name.
"""

from __future__ import annotations

import statistics
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from declared_pairs import DeclaredPairs, PairStanding
from plan_history import ItemHistory, NotesHistory
from public_files import DATA, PublicFiles
from pull_requests import ListedPullRequest, PullRequestListing

from basstler.git.commands import GitCommandRunner
from basstler.plan.model import ItemStatus

MEASURED_AT = datetime(2026, 12, 23, 8, tzinfo=UTC)
"""
When the pull requests were listed; a wait not over by then still lasts.
"""

# %% one wait


@dataclass(frozen=True, kw_only=True)
class DeclaredWait:
    """
    The time an item spent waiting on one thing it declared.
    """

    item: str
    """
    The waiting item, as ``<plan-id>/<item-id>``.
    """

    dependency: str
    """
    What it waited on, as ``<plan-id>/<item-id>``.
    """

    began_at: datetime
    """
    When the plan first declared it.
    """

    opened_at: datetime | None
    """
    When the pull request waited on was opened, ``None`` when it has none.
    """

    left_at: datetime | None
    """
    When the pull request waited on got its last commit of its own, ``None`` before it
    merged.
    """

    ended_at: datetime | None
    """
    When it merged, ``None`` while it has not.
    """

    stopped_at: datetime
    """
    The last moment the wait is known to have lasted: the merge, the plan dropping the
    dependency, or the measurement.
    """

    @property
    def had_pull_request(self) -> bool:
        """
        Whether the pull request waited on was open when the wait began.
        """
        return self.opened_at is not None and self.opened_at <= self.began_at

    @property
    def is_still_lasting(self) -> bool:
        """
        Whether it neither ended nor was dropped from the plan.
        """
        return self.ended_at is None and self.stopped_at == MEASURED_AT

    @property
    def length(self) -> timedelta:
        """
        How long it lasted, as far as it is known.
        """
        return self.stopped_at - self.began_at

    @property
    def stages(self) -> dict[str, timedelta]:
        """
        What a finished wait was spent on, by the stage of the pull request waited on.
        """
        opened_at = max(self.opened_at, self.began_at)
        left_at = min(max(self.left_at, opened_at), self.ended_at)
        return {
            "not started": opened_at - self.began_at,
            "being built": left_at - opened_at,
            "finished, not merged": self.ended_at - left_at,
        }


# %% every wait


@dataclass(frozen=True, kw_only=True)
class DeclaredWaits:
    """
    The waits of every item of basstler, over the plans' whole history.
    """

    git: GitCommandRunner
    """
    The clone.
    """

    declared: DeclaredPairs
    """
    What the items declared.
    """

    def last_own_commit(self, *, pull_request: ListedPullRequest) -> datetime | None:
        """
        :param pull_request: A pull request.
        :return: When it got its last commit that is no merge, ``None`` before it merged.
        """
        if pull_request.merged_at is None:
            return None
        commit = pull_request.merge_commit_sha
        moment = self.git.run(
            "log", "-1", "--no-merges", "--format=%cI", f"{commit}^1..{commit}"
        ).strip()
        return datetime.fromisoformat(moment) if moment else pull_request.merged_at

    def of_item(self, *, history: ItemHistory) -> Iterator[DeclaredWait]:
        """
        :param history: An item of basstler.
        :return: Its waits; none on what had landed when it was declared.
        """
        for dependency_key in sorted(
            {key for version in history.versions for key in version.dependency_keys}
        ):
            awaited = self.declared.items.get(dependency_key)
            if awaited is None or self.declared.is_elsewhere(key=dependency_key):
                continue
            versions = history.versions_naming(dependency_key=dependency_key)
            began_at = versions[0].written_at
            pull_request = self.declared.pull_request_of(key=dependency_key)
            merged_at = None if pull_request is None else pull_request.merged_at
            landed_without_merge = (
                merged_at is None and awaited.latest.item.status is ItemStatus.DONE
            )
            if landed_without_merge or (
                merged_at is not None and merged_at <= began_at
            ):
                continue
            dropped_at = versions[-1].replaced_at or MEASURED_AT
            is_merged_while_declared = merged_at is not None and merged_at <= dropped_at
            yield DeclaredWait(
                item=history.key,
                dependency=dependency_key,
                began_at=began_at,
                opened_at=None if pull_request is None else pull_request.created_at,
                left_at=(
                    None
                    if pull_request is None
                    else self.last_own_commit(pull_request=pull_request)
                ),
                ended_at=merged_at if is_merged_while_declared else None,
                stopped_at=merged_at if is_merged_while_declared else dropped_at,
            )

    def every_wait(self) -> list[DeclaredWait]:
        """
        :return: The waits of every item.
        """
        return [
            wait
            for history in self.declared.items.values()
            if not self.declared.is_elsewhere(key=history.key)
            for wait in self.of_item(history=history)
        ]


# %% the numbers


def in_days(*, length: timedelta) -> float:
    """
    :param length: A length of time.
    :return: It in days, to two digits.
    """
    return round(length / timedelta(days=1), 2)


def median_counting_unfinished(*, waits: list[DeclaredWait]) -> float | None:
    """
    :param waits: Waits, finished or not.
    :return: The Kaplan-Meier median in days: when half are over, a wait still lasting
        counted for as long as it was seen; ``None`` when half are never seen to end.
    """
    share_lasting = 1.0
    ordered = sorted(waits, key=lambda wait: wait.length)
    for position, wait in enumerate(ordered):
        if wait.ended_at is not None:
            share_lasting *= 1 - 1 / (len(ordered) - position)
        if share_lasting <= 1 / 2:
            return in_days(length=wait.length)
    return None


def summary(*, waits: list[DeclaredWait]) -> dict[str, Any]:
    """
    :param waits: Waits of one kind.
    :return: How long they lasted, in days, and what the finished ones were spent on.
    """
    finished = [wait for wait in waits if wait.ended_at is not None]
    total = sum((wait.length for wait in finished), timedelta())
    stages = [wait.stages for wait in finished]
    return {
        "waits": len(waits),
        "finished": len(finished),
        "still_lasting": sum(wait.is_still_lasting for wait in waits),
        "median_of_finished": in_days(
            length=statistics.median(wait.length for wait in finished)
        ),
        "median_counting_unfinished": median_counting_unfinished(waits=waits),
        "median_age_of_unfinished": in_days(
            length=statistics.median(
                wait.length for wait in waits if wait.ended_at is None
            )
        ),
        "share_of_finished_time_by_stage": {
            stage: round(sum((each[stage] for each in stages), timedelta()) / total, 3)
            for stage in stages[0]
        },
    }


def main() -> None:
    """
    Write the waits and their lengths, split by whether work had begun.
    """
    git = GitCommandRunner(working_directory=Path(sys.argv[1]))
    declared = DeclaredPairs(
        items=NotesHistory(git=git, reference="origin/claude/personal-notes").items,
        listing=PullRequestListing.from_file(path=DATA / "pull_requests.json"),
    )
    waits = DeclaredWaits(git=git, declared=declared).every_wait()
    opened_before_merge = sum(
        declared.listing.by_number[pair.later].created_at
        < declared.listing.by_number[pair.earlier].merged_at
        for pair in declared.pairs
    )
    PublicFiles(withheld_words=tuple(sys.argv[2:])).write_data(
        name="wait_lengths.json",
        texts=declared.items,
        content={
            "every wait": summary(waits=waits),
            "on an item with a pull request": summary(
                waits=[wait for wait in waits if wait.had_pull_request]
            ),
            "on an item not started": summary(
                waits=[wait for wait in waits if not wait.had_pull_request]
            ),
            "measured_pairs": declared.standings[PairStanding.MEASURED],
            "pull_request_pairs": len(declared.pairs),
            "later_opened_before_earlier_merged": opened_before_merge,
            "waits": [
                {
                    "item": wait.item,
                    "dependency": wait.dependency,
                    "had_pull_request": wait.had_pull_request,
                    "finished": wait.ended_at is not None,
                    "days": in_days(length=wait.length),
                }
                for wait in sorted(waits, key=lambda wait: (wait.item, wait.dependency))
            ],
        },
    )


if __name__ == "__main__":
    main()
