"""
Counts what the recorded actions explain, by replaying them on the base commit and
asking git what is left.

Run as ``python measure.py <clones> <sample file> <explanations> <output directory>``,
with the harmless-edits experiment's directory on the import path.
"""

from __future__ import annotations

import json
import sys
import tempfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from functools import cached_property
from itertools import pairwise, repeat
from pathlib import Path

from basstler.json_model import ValidatedJSONModel
from basstler.text_file import TextFile

from sample import ChangedPath, DrawnPullRequest, Sample, python_changed_lines
from semantic_diff.action import Effect, Family, Recognition
from semantic_diff.change import PythonChange
from semantic_diff.code_base import CodeBase
from semantic_diff.records import ExplainedPullRequest, RecordOfPullRequest
from semantic_diff.unexplained import LeftReason, Unexplained
from semantic_diff.version_store import LineDiff, VersionStore

# %% what is written down


class MeasuredAction(ValidatedJSONModel):
    """
    One action with the lines it takes off the diff.
    """

    kind: str
    """
    The class of the action.
    """

    sentence: str
    """
    What the reviewer reads.
    """

    family: Family
    """
    The family it is counted in.
    """

    is_removal: bool
    """
    Whether it only takes whole definitions or files out.
    """

    effect: Effect
    """
    What it says about behaviour.
    """

    line_count: int
    """
    How many changed lines fewer git shows after it, white space left out; negative when
    it shows more.
    """

    character_count: int
    """
    How many characters fewer those lines hold.
    """

    @property
    def is_shorter_than_its_lines(self) -> bool:
        """
        Whether its sentence has at most half the characters of the lines it explains.
        """
        return 2 * len(self.sentence) <= self.character_count


class LeftLines(ValidatedJSONModel):
    """
    How many lines are left to read for one reason.
    """

    reason: LeftReason
    """
    The reason.
    """

    is_test: bool
    """
    Whether they are in test files.
    """

    line_count: int
    """
    How many there are, white space left out.
    """


class MeasuredPullRequest(RecordOfPullRequest):
    """
    What the actions of one pull request explain.
    """

    project: str
    """
    Its repository as ``owner/name``.
    """

    seconds: float
    """
    How long finding the actions took.
    """

    is_crash: bool
    """
    Whether finding them crashed.
    """

    is_reproduced: bool
    """
    Whether the actions and then the rest give the head byte for byte.
    """

    changed_line_count: int
    """
    The changed Python lines, those of only white space left out.
    """

    left_line_count: int
    """
    Those left after the actions.
    """

    changed_line_count_with_blank: int
    """
    All changed Python lines.
    """

    left_line_count_with_blank: int
    """
    Those left after the actions.
    """

    line_count_in_repository: int
    """
    All changed Python lines as git counts them in the project's own repository.
    """

    hunk_count: int
    """
    The hunks of the line diff.
    """

    left_hunk_count: int
    """
    The hunks left after the actions.
    """

    other_file_count: int
    """
    The changed files that are not Python.
    """

    possible_match_count: int
    """
    The definitions listed as maybe the same.
    """

    actions: tuple[MeasuredAction, ...]
    """
    The actions, in their order.
    """

    left: tuple[LeftLines, ...]
    """
    The lines left, by reason.
    """

    @property
    def is_valid(self) -> bool:
        """
        Whether its explanation may be shown.
        """
        return self.is_reproduced and not self.is_crash

    @property
    def item_count(self) -> int:
        """
        What a reviewer has to look at with the list: the actions and the hunks left.
        """
        return len(self.actions) + self.left_hunk_count


# %% measuring


@dataclass(frozen=True)
class Measurement:
    """
    The replay of one recorded explanation.
    """

    pull_request: DrawnPullRequest
    """
    The pull request.
    """

    explained: ExplainedPullRequest
    """
    Its recorded actions.
    """

    clones: Path
    """
    The directory holding a clone of each project.
    """

    store: VersionStore
    """
    Where the versions are compared.
    """

    @cached_property
    def change(self) -> PythonChange:
        """
        The changed files of both commits.
        """
        return PythonChange(self.pull_request.commits(self.clones))

    @cached_property
    def states(self) -> tuple[CodeBase, ...]:
        """
        The code before the first action and after each one, made without the head.
        """
        states = [self.change.base]
        for step in self.explained.found.steps:
            states.append(step.apply(states[-1]))
        return tuple(states)

    @cached_property
    def head_tree(self) -> str:
        """
        The head commit's files in the store.
        """
        return self.store.tree(self.change.head_files)

    @cached_property
    def trees(self) -> tuple[str, ...]:
        """
        Each of :attr:`states` in the store.
        """
        return tuple(self.store.tree(self.change.content(code)) for code in self.states)

    @cached_property
    def diffs(self) -> tuple[LineDiff, ...]:
        """
        What git shows between each of :attr:`states` and the head.
        """
        return tuple(self.store.diff(tree, self.head_tree) for tree in self.trees)

    @cached_property
    def is_reproduced(self) -> bool:
        """
        Whether the actions and then the rest give the head byte for byte.
        """
        rest = self.store.patch(self.trees[-1], self.head_tree)
        return self.store.patched(self.trees[-1], rest) == self.head_tree

    @cached_property
    def actions(self) -> tuple[MeasuredAction, ...]:
        """
        Each action with what it takes off the diff.
        """
        return tuple(
            MeasuredAction(
                type(step.action).__name__,
                step.action.sentence,
                step.action.family,
                step.action.is_removal,
                step.judgement.effect,
                len(before.written_lines) - len(after.written_lines),
                before.character_count - after.character_count,
            )
            for step, (before, after) in zip(
                self.explained.found.steps, pairwise(self.diffs), strict=True
            )
        )

    @cached_property
    def left(self) -> tuple[LeftLines, ...]:
        """
        The lines left, by reason.
        """
        rest = Unexplained(Recognition(self.states[-1], self.change.head))
        counts = Counter(
            (
                LeftReason.OTHER_CODE
                if line.path in self.change.unread
                else rest.reason(line),
                ChangedPath(line.path).is_test,
            )
            for line in self.diffs[-1].written_lines
        )
        return tuple(
            LeftLines(reason, is_test, count)
            for (reason, is_test), count in sorted(counts.items())
        )

    def measured(self) -> MeasuredPullRequest:
        """
        :return: Everything counted.
        """
        changes = self.change.commits.file_changes()
        whole, rest = self.diffs[0], self.diffs[-1]
        return MeasuredPullRequest(
            identifier=self.pull_request.identifier,
            project=self.pull_request.project,
            seconds=self.explained.seconds,
            is_crash=bool(self.explained.failure),
            is_reproduced=self.is_reproduced,
            changed_line_count=len(whole.written_lines),
            left_line_count=len(rest.written_lines),
            changed_line_count_with_blank=len(whole.lines),
            left_line_count_with_blank=len(rest.lines),
            line_count_in_repository=python_changed_lines(changes),
            hunk_count=whole.hunk_count,
            left_hunk_count=rest.hunk_count,
            other_file_count=sum(
                not ChangedPath(change.path).is_python for change in changes
            ),
            possible_match_count=len(self.explained.found.possible_matches),
            actions=self.actions,
            left=self.left,
        )


def measure(
    pull_request: DrawnPullRequest, clones: Path, explanations: Path, output: Path
) -> str:
    """
    Measure one pull request and write it down.

    :param pull_request: The pull request.
    :param clones: The directory holding a clone of each project.
    :param explanations: The directory of the recorded actions.
    :param output: The directory to write to.
    :return: One line saying what was found.
    """
    explained = ExplainedPullRequest.read_from(explanations, pull_request.identifier)
    with tempfile.TemporaryDirectory() as scratch:
        store = VersionStore.created_in(Path(scratch))
        measured = Measurement(pull_request, explained, clones, store).measured()
    measured.write_to(output)
    return (
        f"{measured.identifier}: {measured.changed_line_count} lines, "
        f"{measured.left_line_count} left, reproduced {measured.is_reproduced}, "
        f"{len(measured.actions)} actions + {measured.left_hunk_count} hunks instead "
        f"of {measured.hunk_count}"
    )


if __name__ == "__main__":
    clones, sample_path, explanations, output = map(Path, sys.argv[1:])
    sample = Sample.from_json(json.loads(TextFile(sample_path).read()))
    with ProcessPoolExecutor(2) as pool:
        for line in pool.map(
            measure,
            sample.pull_requests,
            repeat(clones),
            repeat(explanations),
            repeat(output),
        ):
            print(line, flush=True)
