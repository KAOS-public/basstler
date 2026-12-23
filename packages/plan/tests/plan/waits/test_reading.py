"""
Tests for :mod:`basstler.plan.waits.reading`: the plans, pull requests and branches of a
repository read together.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.github.repository import PullRequestReference
from basstler.plan.item_bootstrap.exceptions import NotesBranchUnavailableError
from basstler.plan.model import PlanDocument
from basstler.plan.waits.reading import WaitReader
from basstler.shell_configuration import PersonalNotesSetting
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.plan.endless_waits import (
    REPOSITORY,
    pull_request_records,
    read_wait_graph,
)
from basstler_testing.plan_site.notes_remote import publish_notes
from basstler_testing.recorded_pull_requests import RecordedPullRequestSource


def reader_of(*, directory: Path) -> WaitReader:
    """
    :param directory: An empty directory, one part of which stands in for GitHub.
    :return: A reader of the dataset's repository there.
    """
    scratch = directory / "scratch"
    scratch.mkdir()
    return WaitReader(
        repository=REPOSITORY,
        notes_repository=REPOSITORY,
        notes_branch_name=PersonalNotesSetting.BRANCH.default,
        pull_requests=RecordedPullRequestSource(
            records={
                PullRequestReference(repository=REPOSITORY, number=number): record
                for number, record in pull_request_records().items()
            }
        ),
        scratch=scratch,
        remote_root=(directory / "remotes").as_posix(),
    )


def test_the_plans_of_the_notes_branch_are_followed(tmp_path: Path):
    """
    The items read from the branch are the ones its plans hold, and the branch itself is
    among those whose last commit is known.
    """
    plans = DatasetLocation.ENDLESS_WAITS_PLANS.value
    publish_notes(
        tmp_path / "remotes",
        REPOSITORY,
        {
            path.relative_to(plans): TextFile(path=path).read()
            for path in plans.glob(f"*/{PlanDocument.MANIFEST}")
        },
    )
    graph = reader_of(directory=tmp_path).read()
    assert graph.open_items == read_wait_graph().open_items
    assert set(graph.activity.last_commit_times) == {
        PersonalNotesSetting.BRANCH.default
    }


def test_a_repository_without_a_notes_branch_is_refused(tmp_path: Path):
    """
    No plans read is never the same as no waits.
    """
    with pytest.raises(NotesBranchUnavailableError):
        reader_of(directory=tmp_path).read()
