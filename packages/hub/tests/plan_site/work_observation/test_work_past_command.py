"""
Tests for basstler.plan_site.work_past_command: what the commands learning from the work
so far write.
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest

from basstler.github.pull_request_source import GitHubPullRequestSource
from basstler.plan.model import ItemStatus
from basstler.plan_site.recommender_command import recommender_app
from basstler.recommender.effort_estimate import EffortEstimates
from basstler.recommender.exceptions import PrivateFolderMissing
from basstler.recommender.landed_elsewhere import (
    LandedElsewhere,
    MergedElsewhere,
    RepositoryElsewhere,
)
from basstler.recommender.owner_identity import OwnerIdentity
from basstler.recommender.work_findings import WorkFindings
from basstler_testing.constants.paths import PriorityPolicyFile
from basstler_testing.manifest_builders import manifest_item, minimal_plan

from .conftest import FIRST_DAY, FORK, LOOK, UPSTREAM, ObservedWorld


@pytest.fixture(autouse=True)
def recorded_pull_requests(
    observed_world: ObservedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    Answer the commands from what the world records, never from GitHub.
    """
    monkeypatch.setattr(
        GitHubPullRequestSource,
        "from_environment",
        lambda **_: observed_world.pull_requests,
    )


@pytest.fixture
def world_with_open_work(observed_world: ObservedWorld) -> ObservedWorld:
    """
    :return: A world with one piece begun and not ended, and one merged pull request.
    """
    for day, status in ((1, ItemStatus.NOT_STARTED), (2, ItemStatus.IN_PROGRESS)):
        observed_world.notes.save_plans(
            minimal_plan(
                default_repository=str(FORK),
                items=[manifest_item("door", title="Paint", status=status.value)],
            ),
            day=FIRST_DAY + timedelta(days=day),
        )
    observed_world.upstream.start_branch(branch_name="fence")
    observed_world.upstream.commit(
        subject="Build a fence",
        day=FIRST_DAY + timedelta(days=3),
        files={Path("fence.py"): "wood\n"},
    )
    observed_world.upstream.merge_pull_request(
        number=7,
        branch_name="fence",
        day=FIRST_DAY + timedelta(days=4),
        merger_name="Reviewer",
    )
    OwnerIdentity(commit_names=("Someone",)).write_to(
        folder=observed_world.private_folder
    )
    return observed_world


def run(*, command: str, world: ObservedWorld, folder: Path) -> None:
    """
    :param command: One of the commands.
    :param world: The world it looks at.
    :param folder: The private folder it is given.
    """
    recommender_app(
        [
            command,
            *("--private-folder", folder.as_posix()),
            *("--policy", PriorityPolicyFile.DAILY_LIST.as_posix()),
            *("--registry", str(world.notes.dated_repository.repository)),
            *("--landing-repository", str(UPSTREAM)),
            *("--remote-root", world.remote_root.as_posix()),
            *("--looked-at", LOOK.isoformat()),
        ],
        result_action="return_value",
    )


def test_what_merged_work_took_is_written(
    world_with_open_work: ObservedWorld, capsys: pytest.CaptureFixture[str]
):
    """
    One finished piece is not enough to say what is usual, or to guess from.
    """
    folder = world_with_open_work.private_folder
    run(command="estimate-effort", world=world_with_open_work, folder=folder)
    estimates = EffortEstimates.read_from(folder=folder)
    assert estimates.works == ()
    assert (estimates.made_at, estimates.usual_effort) == (LOOK, None)
    assert (folder / EffortEstimates.file_name).as_posix() in capsys.readouterr().out


def test_open_work_is_the_first_habit_written(world_with_open_work: ObservedWorld):
    """
    The one open piece is told, though one case is only an observation.
    """
    folder = world_with_open_work.private_folder
    run(command="find-habits", world=world_with_open_work, folder=folder)
    first, *_ = WorkFindings.read_from(folder=folder).findings
    assert first.title.startswith("1 piece ")


def test_work_merged_in_repositories_nobody_reads_here_counts(
    world_with_open_work: ObservedWorld,
):
    """
    The private folder names one pull request of the owner's tools.
    """
    folder = world_with_open_work.private_folder
    LandedElsewhere(
        repositories=(
            RepositoryElsewhere(
                repository=FORK,
                focus_area_name="tooling",
                pull_requests=(
                    MergedElsewhere(
                        pull_request_number=1,
                        landed_at=LOOK - timedelta(days=10),
                        hand_written_line_count=10,
                    ),
                ),
            ),
        )
    ).write_to(folder=folder)
    run(command="find-habits", world=world_with_open_work, folder=folder)
    assert "share-of-own-tools" in {
        finding.identifier for finding in WorkFindings.read_from(folder=folder).findings
    }


def test_an_unknown_owner_is_told(
    world_with_open_work: ObservedWorld, capsys: pytest.CaptureFixture[str]
):
    """
    Without their names nothing merged is theirs.
    """
    folder = world_with_open_work.private_folder
    (folder / OwnerIdentity.file_name).unlink()
    run(command="find-habits", world=world_with_open_work, folder=folder)
    assert OwnerIdentity.file_name in capsys.readouterr().err


@pytest.mark.parametrize("command", ["estimate-effort", "find-habits"])
def test_a_missing_private_folder_is_refused(
    observed_world: ObservedWorld, tmp_path: Path, command: str
):
    """
    Neither command creates the folder.
    """
    with pytest.raises(PrivateFolderMissing):
        run(command=command, world=observed_world, folder=tmp_path / "missing")
