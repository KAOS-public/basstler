"""
Tests for reading the past: nothing that happened from a day on is known on it.
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from basstler.git.commands import GitCommandRunner
from basstler.locations import ProjectLocation
from basstler.plan.dependencies import ItemReference
from basstler.plan.model import PlanDocument
from basstler.recommender.forecast.plan_history import (
    PlanHistory,
    SavedManifestReader,
)
from basstler.recommender.forecast.pull_request_history import (
    PullRequestHistory,
    PullRequestLifetime,
)
from basstler.text_file import TextFile
from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.github.recorded_client import RecordedGitHubClient
from basstler_testing.manifest_builders import manifest_item

from .history_builders import (
    FIRST_DAY,
    FORECAST_DAY,
    REPOSITORY,
    pull_request,
    pull_request_answer,
    saved_plan,
)

ONE_DAY = timedelta(days=1)
"""
The step between two days.
"""

# %% pull requests


def test_a_merge_is_unknown_on_the_day_it_happens():
    """
    A day is looked at from its first moment.
    """
    merged = pull_request(1, opened_on=FIRST_DAY, merged_on=FIRST_DAY + ONE_DAY)
    history = PullRequestHistory(pull_requests=(merged,))
    on_the_day = history.as_known_on(day=merged.merged_on)
    assert on_the_day.pull_requests == (pull_request(1, opened_on=FIRST_DAY),)
    assert history.as_known_on(day=merged.merged_on + ONE_DAY) == history


def test_a_pull_request_is_unknown_on_the_day_it_is_opened():
    """
    Only what was opened before the day is known.
    """
    history = PullRequestHistory(pull_requests=(pull_request(1, opened_on=FIRST_DAY),))
    assert history.as_known_on(day=FIRST_DAY).pull_requests == ()


def test_only_open_pull_requests_are_read_for_their_lines():
    """
    A listing leaves the changed lines out, which takes a request each.
    """
    merged = pull_request_answer(1, opened_on=FIRST_DAY, merged_on=FIRST_DAY)
    still_open = pull_request_answer(2, opened_on=FIRST_DAY)
    client = RecordedGitHubClient(
        pages={f"/{REPOSITORY.every_pull_request_path}": [[merged, still_open]]},
        responses={
            f"/{REPOSITORY.pull_request_path(number=2)}": still_open
            | {"additions": 30, "deletions": 12}
        },
    )
    history = PullRequestHistory.read(client=client, repository=REPOSITORY)
    counted = history.with_open_lines_counted(client=client, repository=REPOSITORY)
    assert [known.changed_line_count for known in history.pull_requests] == [None, None]
    assert [known.changed_line_count for known in counted.pull_requests] == [None, 42]


# %% plans


def test_a_day_holds_the_plans_saved_before_it():
    """
    A version saved during a day is known from the next one on.
    """
    first = saved_plan(manifest_item("a"))
    second = saved_plan(manifest_item("b"), saved_on=FIRST_DAY + ONE_DAY)
    history = PlanHistory(
        repository=REPOSITORY,
        manifests=(first, second),
        last_day=FIRST_DAY + 2 * ONE_DAY,
    )
    assert {day: plans.plans for day, plans in history.days.items()} == {
        FIRST_DAY + ONE_DAY: (first.plan,),
        FIRST_DAY + 2 * ONE_DAY: (second.plan,),
    }


def test_a_renamed_repository_keeps_its_earlier_names():
    """
    The names are those the plans of today's repository had before.
    """
    former_name = "former-owner/repo"
    history = PlanHistory(
        repository=REPOSITORY,
        manifests=(
            saved_plan(default_repository=former_name),
            saved_plan(saved_on=FIRST_DAY + ONE_DAY),
            saved_plan(id="elsewhere", default_repository="owner/other"),
        ),
        last_day=FORECAST_DAY,
    )
    assert history.repository_names == {former_name, REPOSITORY.full_name}


def test_a_link_outlives_the_item_it_was_saved_on():
    """
    An item dropped once it landed still says which pull request landed it.
    """
    linked = saved_plan(manifest_item("a", pull_request_number=7))
    dropped = saved_plan(manifest_item("b"), saved_on=FIRST_DAY + ONE_DAY)
    history = PlanHistory(
        repository=REPOSITORY, manifests=(linked, dropped), last_day=FORECAST_DAY
    )
    item = ItemReference(item_identifier="a", plan_id=linked.plan.id)
    assert history.pull_request_numbers_by_item(before=FORECAST_DAY) == {item: 7}
    assert history.pull_request_numbers_by_item(before=FIRST_DAY) == {}


def test_every_version_of_a_manifest_is_read_from_the_notes_branch(tmp_path: Path):
    """
    A deleted manifest is a version holding no plan.
    """
    git = GitCommandRunner(working_directory=tmp_path)
    git.run("init", "--quiet")
    git.run("config", "user.name", "Reader")
    git.run("config", "user.email", "reader@example.org")
    manifest = tmp_path / ProjectLocation.PLANS / "bootstrap" / PlanDocument.MANIFEST
    manifest.parent.mkdir(parents=True)
    text = TextFile(path=DatasetLocation.BOOTSTRAP_PLAN).read()
    TextFile(path=manifest).write(text=text)
    git.run("add", "--all")
    git.run("commit", "--quiet", "--message", "Save the plan")
    manifest.unlink()
    git.run("commit", "--quiet", "--all", "--message", "Delete the plan")

    versions = SavedManifestReader(git=git, notes_reference="HEAD").read()

    path = manifest.relative_to(tmp_path).as_posix()
    assert [version.path for version in versions] == [path, path]
    assert [version.plan is None for version in versions] == [False, True]


def test_a_pull_request_is_written_and_read_back_unchanged():
    """
    The experiment keeps the pull requests in a file.
    """
    known = pull_request(1, opened_on=FIRST_DAY, additions=3, deletions=4)
    assert PullRequestLifetime.from_json(data=known.to_json()) == known
