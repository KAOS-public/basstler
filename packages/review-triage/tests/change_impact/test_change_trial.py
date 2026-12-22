"""
Tests for trying a change in a throwaway copy, whatever runs there.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from basstler.change_impact.change_trial import ChangeTrial, ResultDifference, Trial
from basstler.change_impact.exceptions import ChangeDoesNotMerge
from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.text_file import TextFile

# %% a run that is no test


@dataclass(frozen=True)
class FileSizeTrial(Trial):
    """
    Measures the text files of the copy, as a simulated run would end in measurements.
    """

    copies: list[Path] = field(default_factory=list)

    def results(self, copy: Path) -> Mapping[str, str]:
        self.copies.append(copy)
        return {
            path.name: str(len(TextFile(path).read())) for path in copy.glob("*.txt")
        }


@pytest.fixture
def git(scratch_repository) -> GitCommandRunner:
    return GitCommandRunner(scratch_repository.project_root)


def commit(git: GitCommandRunner, parent: GitCommit | None, **texts: str) -> GitCommit:
    """
    :return: A commit on *parent* holding each text in a file named after its keyword.
    """
    if parent is not None:
        git.run("checkout", "--quiet", "--detach", parent.object_hash)
    for name, text in texts.items():
        TextFile(git.working_directory / f"{name}.txt").write(text)
    git.run("add", "--all")
    git.run("commit", "--quiet", "--message", "Change the texts")
    return GitCommit(git.commit_at("HEAD"))


# %% trying a change


def test_a_change_is_tried_on_a_base_that_moved_on(git):
    start = commit(git, None, first="a", second="a")
    base = commit(git, start, second="aa")
    head = commit(git, start, first="aaa")
    change = ChangeTrial(git, base, head)
    trial = FileSizeTrial()

    differences = change.differences(
        change.results_at(base, trial),
        change.results_at(change.changed_commit(), trial),
    )

    assert differences == (ResultDifference("first.txt", "1", "3"),)


def test_every_copy_is_removed(git):
    base = commit(git, None, first="a")
    trial = FileSizeTrial()

    ChangeTrial(git, base, base).results_at(base, trial)

    assert [copy.exists() for copy in trial.copies] == [False]


def test_a_change_containing_its_base_is_tried_as_it_is(git):
    base = commit(git, None, first="a")
    head = commit(git, base, first="b")

    assert ChangeTrial(git, base, head).changed_commit() == head


def test_a_conflicting_change_is_refused(git):
    start = commit(git, None, first="a")
    base = commit(git, start, first="b")
    head = commit(git, start, first="c")

    with pytest.raises(ChangeDoesNotMerge):
        ChangeTrial(git, base, head).changed_commit()
