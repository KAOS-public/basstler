"""
Measures what hides changed lines today and what the existing prover proves:
``python measure.py <directory of clones>``.
"""

from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from basstler.git.commit_range import CommitRange, FileVersions
from basstler.github.pull_request_changes import (
    BranchTip,
    PullRequestChanges,
    RestPullRequest,
    StartCommit,
    StartReason,
)
from basstler.json_model import ValidatedJSONModel
from basstler.review_triage.comparison import MechanicalFile
from basstler.review_triage.mechanical_split import MechanicalTree
from basstler.review_triage.triage import PullRequestTriager
from basstler.text_file import TextFile

from changed_lines import Difference, LineKind, PythonText
from sample import DATA_DIRECTORY, ChangedPath, DrawnPullRequest, Sample

MEASUREMENTS_DIRECTORY = DATA_DIRECTORY / "measurements"
"""
Where the measurement of each pull request is written.
"""

# %% the record


class MeasuredSide(ValidatedJSONModel):
    """
    The changed lines of one version of a file, each as its number.
    """

    kinds: dict[int, LineKind]
    """
    What each changed line holds.
    """

    visible_without_whitespace: tuple[int, ...]
    """
    The lines a diff ignoring whitespace still shows.
    """

    unproven: tuple[int, ...]
    """
    The lines the prover does not prove.
    """


class MeasuredFile(ValidatedJSONModel):
    """
    One changed Python file.
    """

    path: str
    """
    Its path after the change, or before it when the file is deleted.
    """

    is_test: bool
    """
    Whether it is a test.
    """

    has_same_tree: bool
    """
    Whether both versions have the same syntax tree.
    """

    mechanical_kinds: tuple[str, ...] | None
    """
    The kinds of change the prover finds in the file, ``None`` when it needs review.
    """

    removed: MeasuredSide
    """
    The lines gone from the version before.
    """

    added: MeasuredSide
    """
    The lines new in the version after.
    """


class MeasuredPullRequest(ValidatedJSONModel):
    """
    One pull request's measurement.
    """

    identifier: str
    """
    The pull request.
    """

    other_changed_lines: int
    """
    The lines changed in files that are not Python.
    """

    files: tuple[MeasuredFile, ...]
    """
    Its changed Python files.
    """

    @classmethod
    def recorded(cls, identifier: str) -> MeasuredPullRequest:
        """
        :param identifier: A pull request.
        :return: Its recorded measurement.
        """
        path = MEASUREMENTS_DIRECTORY / f"{identifier}.json"
        return cls.from_json(json.loads(TextFile(path).read()))


# %% the prover


def whole_change(commits: CommitRange, number: int) -> PullRequestChanges:
    """
    :param commits: A range of commits.
    :param number: The number to give the pull request making it.
    :return: The range as a pull request the prover can judge.
    """
    pull_request = RestPullRequest(
        number=number,
        node_identifier="",
        description="",
        base=BranchTip(repository=None, commit=commits.base_commit, branch="base"),
        head=BranchTip(repository=None, commit=commits.head_commit, branch="head"),
    )
    start = StartCommit(commits.base_commit, StartReason.MERGE_BASE)
    return PullRequestChanges(pull_request, commits, commits.file_versions(), start)


@dataclass(frozen=True)
class FileMeasurement:
    """
    Measures one changed Python file.
    """

    tree: MechanicalTree
    """
    The pull request, judged by the prover.
    """

    change: FileVersions
    """
    The file.
    """

    @cached_property
    def before(self) -> PythonText:
        """
        The version before.
        """
        return PythonText(self.change.base_text or "")

    @cached_property
    def after(self) -> PythonText:
        """
        The version after.
        """
        return PythonText(self.change.head_text or "")

    def difference(self, before: str, after: str, *options: str) -> Difference:
        """
        :param before: The text of one version.
        :param after: The text of a later one.
        :param options: Further options of ``git diff``.
        :return: What differs.
        """
        return Difference.between(
            self.tree.changes.commits.git, before, after, *options
        )

    def unproven(self, mechanical_text: str) -> tuple[set[int], set[int]]:
        """
        :param mechanical_text: The version making only the changes the prover proves.
        :return: The removed and the added lines it does not prove.
        """
        proven = self.difference(self.before.text, mechanical_text)
        rest = self.difference(mechanical_text, self.after.text)
        removed: set[int] = set()
        shift = 0
        for hunk in proven.hunks:
            if rest.removed.intersection(hunk.added):
                removed.update(hunk.removed)
        steps = {
            hunk.removed.stop if hunk.removed else hunk.removed.start + 1: (
                len(hunk.added) - len(hunk.removed)
            )
            for hunk in proven.hunks
        }
        for number in range(1, len(self.before.lines) + 1):
            shift += steps.get(number, 0)
            if number not in proven.removed and number + shift in rest.removed:
                removed.add(number)
        return removed, set(rest.added)

    def side(
        self,
        text: PythonText,
        changed: frozenset[int],
        visible: frozenset[int],
        unproven: set[int],
    ) -> MeasuredSide:
        """
        :param text: One version of the file.
        :param changed: Its changed lines.
        :param visible: Its lines a diff ignoring whitespace shows.
        :param unproven: Its lines the prover does not prove.
        :return: The measurement of that version.
        """
        return MeasuredSide(
            {number: text.kind_of(number) for number in sorted(changed)},
            tuple(sorted(changed & visible)),
            tuple(sorted(changed & unproven)),
        )

    def measured(self) -> MeasuredFile:
        """
        :return: The measurement of the file.
        """
        whole = self.difference(self.before.text, self.after.text)
        visible = self.difference(
            self.before.text, self.after.text, "--ignore-all-space"
        )
        verdict = self.tree.triager.triage(self.change)
        if isinstance(verdict, MechanicalFile):
            kinds = tuple(sorted(str(kind) for kind in verdict.kinds))
            unproven_removed, unproven_added = set[int](), set[int]()
        else:
            kinds = None
            unproven_removed, unproven_added = self.unproven(
                self.tree.mechanical_text(self.change) or ""
            )
        path = ChangedPath(self.change.path)
        return MeasuredFile(
            path.path.as_posix(),
            path.is_test,
            self.before.has_tree_of(self.after),
            kinds,
            self.side(self.before, whole.removed, visible.removed, unproven_removed),
            self.side(self.after, whole.added, visible.added, unproven_added),
        )


# %% one pull request


def measure(drawn: DrawnPullRequest, clones: Path) -> str:
    """
    Measure a pull request and write its record.

    :param drawn: The pull request.
    :param clones: The directory holding the clones.
    :return: Its identifier.
    """
    changes = whole_change(drawn.commits(clones), drawn.number)
    tree = MechanicalTree(changes, PullRequestTriager(workers=1).file_triager(changes))
    python_files = [
        change for change in changes.files if ChangedPath(change.path).is_python
    ]
    measured = MeasuredPullRequest(
        drawn.identifier,
        sum(
            change.changed_lines
            for change in changes.files
            if not ChangedPath(change.path).is_python
        ),
        tuple(FileMeasurement(tree, change).measured() for change in python_files),
    )
    MEASUREMENTS_DIRECTORY.mkdir(parents=True, exist_ok=True)
    TextFile(MEASUREMENTS_DIRECTORY / f"{drawn.identifier}.json").write(
        json.dumps(measured.to_json()) + "\n"
    )
    return drawn.identifier


def main() -> None:
    """
    Measure every drawn pull request, or those named after the clones.
    """
    clones = Path(sys.argv[1])
    wanted = set(sys.argv[2:])
    chosen = [
        drawn
        for drawn in Sample.drawn().pull_requests
        if not wanted or drawn.identifier in wanted
    ]
    with ProcessPoolExecutor() as pool:
        for identifier in pool.map(measure, chosen, [clones] * len(chosen)):
            print(identifier, flush=True)


if __name__ == "__main__":
    main()
