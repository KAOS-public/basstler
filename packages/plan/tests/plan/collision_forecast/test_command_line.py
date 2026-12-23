"""
Covers which items can be started, how running work is named, and what the command
prints, on a scratch repository with a notes branch.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest

from basstler.git.commands import GitCommandRunner
from basstler.github.repository import Repository
from basstler.plan.collision_forecast.command_line import (
    CheckoutForecast,
    print_start_set,
)
from basstler.plan.collision_forecast.exceptions import UnknownWorkError
from basstler.plan.collision_forecast.planned_items import PlannedItems
from basstler.plan.model import ItemStatus, PlanDocument, PlanManifest
from basstler_testing.scratch_repository import ScratchRepository

NOTES = "notes"
REPOSITORY = Repository(owner="owner", name="project")
MODEL = "packages/plan/model.py"
PAGE = "packages/site/page.py"


def item(identifier: str, **values: object) -> dict[str, object]:
    """
    :param identifier: The item's id.
    :param values: What it says besides, a title and the status it starts with unless
        given.
    :return: The item as a manifest holds it.
    """
    return {
        "id": identifier,
        "title": identifier,
        "status": ItemStatus.NOT_STARTED.value,
        **values,
    }


@dataclass(frozen=True, kw_only=True)
class PlannedCheckout:
    """
    A checkout with a plan on its notes branch and one running branch.
    """

    repository: ScratchRepository
    """
    The checkout.
    """

    @property
    def git(self) -> GitCommandRunner:
        """
        Git in the checkout.
        """
        return self.repository.git

    @property
    def items(self) -> PlannedItems:
        """
        The items its notes hold.
        """
        return PlannedItems.at(
            notes_commit=self.git.commit_at(reference=NOTES),
            repository=REPOSITORY,
            git=self.git,
        )

    @property
    def forecast(self) -> CheckoutForecast:
        """
        The forecast of its items.
        """
        return CheckoutForecast(git=self.git, remote="origin", base="main", notes=NOTES)


@pytest.fixture
def planned_checkout(tmp_path: Path) -> PlannedCheckout:
    """
    Two files changed by one commit each, and a plan whose running item changed the
    model on its branch.
    """
    repository = ScratchRepository.create(parent_directory=tmp_path)
    git = repository.git
    git.run("checkout", "-q", "-b", "main")
    for path in (MODEL, PAGE):
        repository.write(relative_path=path, content="x = 1\n")
        repository.commit_everything(message=f"Add {path}")
    git.run("remote", "add", "origin", REPOSITORY.clone_url)
    git.run("update-ref", "refs/remotes/origin/main", "main")
    git.run("checkout", "-q", "-b", "running")
    repository.write(relative_path=MODEL, content="x = 2\n")
    repository.commit_everything(message="Change the model")
    git.run("update-ref", "refs/remotes/origin/claude/running", "running")
    git.run("checkout", "-q", "-b", NOTES, "main")
    manifest = PlanManifest(
        content={
            "id": "pages",
            "default_repository": REPOSITORY.full_name,
            "items": [
                item("landed", status=ItemStatus.DONE.value),
                item(
                    "running",
                    status=ItemStatus.IN_PROGRESS.value,
                    branch="claude/running",
                    pull_request_number=7,
                ),
                item("model", notes=f"Split `{MODEL}`", depends_on=["landed"]),
                item("page", notes=f"Split `{PAGE}`"),
                item("waiting", depends_on=["pages/running"]),
                item("elsewhere", repository="owner/other"),
                item("parked", status=ItemStatus.DEFERRED.value),
            ],
        }
    )
    repository.write(
        relative_path=PlanDocument.MANIFEST.path_within_notes_branch(
            plan_identifier="pages"
        ),
        content=manifest.text,
    )
    repository.commit_everything(message="Plan")
    git.run("checkout", "-q", "main")
    return PlannedCheckout(repository=repository)


def test_untouched_items_with_landed_dependencies_are_startable(planned_checkout):
    """
    Started, parked, waiting and other repositories' items are not offered.
    """
    startable = [planned.label for planned in planned_checkout.items.startable()]

    assert startable == ["pages/model", "pages/page"]


@pytest.mark.parametrize("text", ["pages/running", "7", "#7"])
def test_running_work_is_named_by_item_or_pull_request(planned_checkout, text):
    """
    An item is found by its label and by its pull request's number.
    """
    assert planned_checkout.items.named(text=text).label == "pages/running"


def test_work_no_plan_holds_is_refused(planned_checkout):
    """
    A number no item records is an error, not work that collides with nothing.
    """
    with pytest.raises(UnknownWorkError):
        planned_checkout.items.named(text="8")


def test_the_files_a_running_branch_changed_keep_an_item_waiting(planned_checkout):
    """
    What a running branch changed counts although its item describes nothing.
    """
    start_set = planned_checkout.forecast.start_set(running=("7",), plans=(), count=5)

    assert [forecast.work.label for forecast in start_set.chosen] == ["pages/page"]
    (collision,) = start_set.left_out
    assert collision.candidate.work.label == "pages/model"
    assert collision.obstacle.work.label == "pages/running"
    assert collision.shared_paths[0].as_posix() == MODEL


def test_the_command_names_what_to_start_and_why_the_rest_waits(
    planned_checkout, monkeypatch, capsys
):
    """
    The printed report holds the choice and, for the rest, the file in the way.
    """
    monkeypatch.chdir(planned_checkout.repository.project_root)

    print_start_set(running=("pages/running",), notes=NOTES)

    started, waiting = capsys.readouterr().out.split("Wait, ")
    assert "pages/page" in started
    assert "pages/model" not in started
    assert "pages/model" in waiting
    assert MODEL in waiting
