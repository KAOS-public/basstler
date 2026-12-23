"""
Counts, on the recorded history, what the collisions come from and that no forecast read
anything later than the start of its work:
``python -m experiments.collision_forecast.explain <clone>``.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path, PurePosixPath

from basstler.class_property import classproperty
from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner
from basstler.text_file import TextFile

from experiments.collision_forecast.measure import (
    CollisionKind,
    HasHistory,
    History,
    Measurement,
    Method,
    write_json,
)
from experiments.collision_forecast.recorded import (
    ConcurrentPair,
    RecordedFile,
    RecordedHistory,
)

REGISTRY_FILES = frozenset(("locations.py", "paths.py"))
"""
The files in which every new file of the product and of its tests gets a line.
"""


@dataclass(frozen=True, kw_only=True)
class Hindsight(HasHistory, Method):
    """
    Warns of two pull requests that did change one file, which nobody can know before.
    """

    @classproperty
    def name(cls) -> str:
        return "the files really changed"

    def warns(self, *, pair: ConcurrentPair) -> bool:
        changed = {
            pull_request.number: set(pull_request.changed_paths)
            for pull_request in self.history.recorded.pull_requests
            if pull_request.number in (pair.earlier_number, pair.later_number)
        }
        return bool(changed[pair.earlier_number] & changed[pair.later_number])


@dataclass(frozen=True, kw_only=True)
class CollisionOrigins:
    """
    What the text conflicts of a set of pairs come from.
    """

    conflicts: int
    """
    How many pairs conflict.
    """

    by_the_pair_alone: int
    """
    How many conflict without a third pull request's part in it.
    """

    with_a_long_open_pull_request: int
    """
    How many involve a pull request open for more than two weeks.
    """

    alone_only_in_registries: int
    """
    How many of :attr:`by_the_pair_alone` conflict in no file but the registries.
    """

    alone_in_registries_too: int
    """
    How many of :attr:`by_the_pair_alone` conflict in a registry, whatever else.
    """

    most_frequent_files: dict[str, int]
    """
    The files most of :attr:`by_the_pair_alone` conflict in, with how many do.
    """

    @classmethod
    def of(
        cls, *, pairs: Sequence[ConcurrentPair], history: RecordedHistory
    ) -> CollisionOrigins:
        """
        :param pairs: The pairs to explain.
        :param history: The history they are part of.
        :return: The counts.
        """
        long_open = {
            pull_request.number
            for pull_request in history.pull_requests
            if pull_request.end - pull_request.start > timedelta(weeks=2)
        }
        conflicting = [pair for pair in pairs if pair.has_text_conflict]
        files = [
            {
                PurePosixPath(path).name
                for path in pair.paths_conflicting_by_the_pair_alone
            }
            for pair in conflicting
            if pair.paths_conflicting_by_the_pair_alone
        ]
        return cls(
            conflicts=len(conflicting),
            by_the_pair_alone=len(files),
            with_a_long_open_pull_request=sum(
                bool({pair.earlier_number, pair.later_number} & long_open)
                for pair in conflicting
            ),
            alone_only_in_registries=sum(names <= REGISTRY_FILES for names in files),
            alone_in_registries_too=sum(
                bool(names & REGISTRY_FILES) for names in files
            ),
            most_frequent_files=dict(
                Counter(name for names in files for name in names).most_common(8)
            ),
        )


def count_later_sources(*, history: RecordedHistory, git: GitCommandRunner) -> int:
    """
    :param history: The recorded history.
    :param git: The clone it was recorded from.
    :return: How many forecasts read a commit not older than their work.
    """
    return sum(
        datetime.fromisoformat(
            git.run(
                "log", GitOption.ONE_COMMIT, GitOption.COMMITTER_DATE_FORMAT, commit
            )
        )
        >= pull_request.start
        for pull_request in history.pull_requests
        for commit in (pull_request.main_commit, pull_request.item.notes_commit)
    )


if __name__ == "__main__":
    recorded = RecordedHistory.from_json(
        data=json.loads(TextFile(path=RecordedFile.HISTORY).read())
    )
    history = History(recorded=recorded, work_by_number={})
    findings = {
        "forecasts_reading_something_later": count_later_sources(
            history=recorded,
            git=GitCommandRunner(working_directory=Path(sys.argv[1])),
        ),
        "origins": {
            name: asdict(CollisionOrigins.of(pairs=pairs, history=recorded))
            for name, pairs in (
                ("older", history.period(is_test=False).pairs),
                ("newest", history.period(is_test=True).pairs),
            )
        },
        "knowing_the_files": [
            Measurement(history.period(is_test=is_test), kind)
            .result(method=Hindsight(history=history))
            .to_json()
            for is_test in (False, True)
            for kind in CollisionKind
        ],
    }
    write_json(path=RecordedFile.FINDINGS, content=findings)
    print(json.dumps(findings, indent=1))
