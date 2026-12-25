"""
Tests for :mod:`basstler.plan.plan_check`: what it finds in plans the default branch has
overtaken, what it repairs and what it leaves alone.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path, PurePosixPath

import pytest

from basstler.git.commit import GitCommit
from basstler.git.personal_notes import PersonalNotesBranch
from basstler.github.client import HttpMethod
from basstler.github.exceptions import GitHubUnreachableError
from basstler.github.pull_request_source import GitHubPullRequestSource
from basstler.github.pull_request_state import PullRequestRecord
from basstler.github.repository import PullRequestReference, Repository
from basstler.github.states import RestPullRequestState
from basstler.locations import ProjectLocation
from basstler.plan.locations import PlanProjectLocation
from basstler.plan.model import PlanDocument, PlanManifest
from basstler.plan.plan_check.answers import PlanCheckAnswers
from basstler.plan.plan_check.command import check_plans, dismiss
from basstler.plan.plan_check.default_branch import DefaultBranch
from basstler.plan.plan_check.finding import FaultKind, Finding, SafeRepair
from basstler.plan.plan_check.plan_check import PlanCheck, PlanCheckReport
from basstler.plan.plan_check.repair import PlanRepairs
from basstler.plan.plan_check.written_items import WrittenPlans
from basstler.shell_configuration import FetchedBranchReference
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.recorded_pull_requests import RecordedPullRequestSource
from basstler_testing.scratch_repository import ScratchRepository

# %% the project and its plans

REPOSITORY = Repository.parse(text="cook/bakery")
"""
The repository the plans' items land in.
"""

FIRST_DAY = datetime(2030, 5, 1, 12, tzinfo=UTC)
"""
The day the project starts, before its plans are written.
"""

LANDED = PullRequestRecord(
    state=RestPullRequestState.CLOSED,
    merged_at=FIRST_DAY + timedelta(days=3),
    merges_into_default_branch=True,
)
"""
A pull request merged into the default branch.
"""


def dataset_files(*, directory: Path) -> dict[Path, str]:
    """
    :param directory: A directory of the dataset.
    :return: The text of each file in it, by its path from there.
    """
    return {
        path.relative_to(directory): TextFile(path=path).read()
        for path in sorted(directory.rglob("*"))
        if path.is_file()
    }


def plan_files(*, directory: Path) -> dict[Path, str]:
    """
    :param directory: A directory of the dataset holding plans.
    :return: The text of each file in it, by its path on the notes branch.
    """
    return {
        ProjectLocation.PLANS / path: text
        for path, text in dataset_files(directory=directory).items()
    }


class Bakery:
    """
    A project and its notes branch, each commit made a day after the one before.
    """

    def __init__(
        self, *, repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """
        :param repository: The clone the project is committed to.
        :param monkeypatch: Sets the day of each commit.
        """
        self.repository = repository
        self.monkeypatch = monkeypatch
        self.day = FIRST_DAY

    def start_day(self) -> None:
        """
        Make the commits that follow on the next day.
        """
        self.day += timedelta(days=1)
        self.monkeypatch.setenv("GIT_COMMITTER_DATE", self.day.isoformat())

    def commit(self, *, files: Mapping[Path, str], message: str) -> None:
        """
        :param files: The files to write, by path from the project's root.
        :param message: The commit's message.
        """
        self.start_day()
        for path, text in files.items():
            self.repository.write(relative_path=path, content=text)
        self.repository.commit_everything(message=message)

    def write_notes(self, *, files: Mapping[Path, str]) -> None:
        """
        :param files: The files to write on the notes branch.
        """
        self.start_day()
        for path, text in files.items():
            self.repository.update_notes_branch_file(relative_path=path, content=text)

    @property
    def notes_branch(self) -> PersonalNotesBranch:
        """
        The notes branch.
        """
        return PersonalNotesBranch.from_clone(git=self.repository.git, environment={})

    def check(
        self, *, pull_requests: RecordedPullRequestSource, reading_list_length: int = 25
    ) -> PlanCheck:
        """
        :param pull_requests: What GitHub says.
        :param reading_list_length: How many items a reader is given.
        :return: The check of the latest notes against the project's latest commit.
        """
        self.notes_branch.fetch()
        git = self.repository.git
        return PlanCheck(
            plans=WrittenPlans(
                git=git,
                commit=GitCommit(
                    object_hash=git.commit_at(
                        reference=FetchedBranchReference.PERSONAL_NOTES
                    )
                ),
            ),
            default_branch=DefaultBranch(
                repository=REPOSITORY,
                git=git,
                commit=GitCommit(object_hash=git.commit_at(reference="HEAD")),
            ),
            pull_request_source=pull_requests,
            reading_list_length=reading_list_length,
        )

    def report(self, *, pull_requests: RecordedPullRequestSource) -> PlanCheckReport:
        """
        :param pull_requests: What GitHub says.
        :return: What the check finds, nothing having been said no to.
        """
        return self.check(pull_requests=pull_requests).report(
            answers=PlanCheckAnswers()
        )


@pytest.fixture
def pull_requests() -> RecordedPullRequestSource:
    """
    :return: GitHub with two merged pull requests, an open and a closed one.
    """
    return RecordedPullRequestSource(
        records={
            PullRequestReference(repository=REPOSITORY, number=number): record
            for number, record in {
                5: LANDED,
                7: LANDED,
                8: PullRequestRecord(state=RestPullRequestState.OPEN),
                9: PullRequestRecord(state=RestPullRequestState.CLOSED),
            }.items()
        }
    )


@pytest.fixture
def bakery(
    notes_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
) -> Bakery:
    """
    :return: The project, whose plans were written before its latest change landed.
    """
    bakery = Bakery(repository=notes_repository, monkeypatch=monkeypatch)
    dataset = DatasetLocation.PLAN_CHECK.value
    bakery.commit(
        files=dataset_files(directory=dataset / "project-before"), message="Open"
    )
    bakery.write_notes(files=plan_files(directory=dataset / "earlier-notes"))
    bakery.write_notes(files=plan_files(directory=dataset / "notes"))
    notes_repository.run_git("checkout", "--quiet", "-b", "dough-mixer")
    bakery.commit(
        files=dataset_files(directory=dataset / "project-after"),
        message="Bake on electricity, and write a menu of breads",
    )
    notes_repository.run_git("checkout", "--quiet", "-")
    bakery.start_day()
    notes_repository.run_git(
        "merge",
        "--quiet",
        "--no-ff",
        "-m",
        "Merge pull request #7 from cook/dough-mixer\n\nKnead the dough in a mixer",
        "dough-mixer",
    )
    bakery.commit(files={Path("door.txt"): "blue\n"}, message="Paint the door")
    return bakery


@pytest.fixture
def findings(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
) -> dict[FaultKind, list[Finding]]:
    """
    :return: What the check finds, by kind.
    """
    found = bakery.report(pull_requests=pull_requests).findings
    return {
        kind: [finding for finding in found if finding.kind is kind]
        for kind in FaultKind
    }


# %% each kind of fault


@pytest.mark.parametrize(
    ("kind", "items"),
    [
        (FaultKind.FOLDED_WORK_LANDED, ["bakery/hand-kneading", "bakery/scones"]),
        (FaultKind.LANDED_AS_ANOTHER_CHANGE, ["bakery/mixer"]),
        (
            FaultKind.WAIT_IS_OVER,
            ["bakery/pizza", "bakery/rolls", "bakery/sourdough"],
        ),
        (FaultKind.NAME_GONE, ["bakery/chimney"]),
        (FaultKind.PULL_REQUEST_CLOSED, ["bakery/waffles"]),
        (FaultKind.DROPPED_ITEM_KEPT, ["bakery/pretzels"]),
        (FaultKind.PLANNED_TWICE, ["bakery/cake-tin"]),
    ],
)
def test_each_fault_is_found_in_the_items_that_have_it(
    findings: dict[FaultKind, list[Finding]], kind: FaultKind, items: list[str]
):
    """
    A kind of fault is found in every item of the plans that has it, and in no other.
    """
    assert [finding.item for finding in findings[kind]] == items


def test_a_finding_quotes_the_item_and_addresses_what_landed(
    findings: dict[FaultKind, list[Finding]],
):
    """
    A wait that is over is shown by the sentence saying so and the merged pull request.
    """
    rolls = next(
        finding
        for finding in findings[FaultKind.WAIT_IS_OVER]
        if finding.item == "bakery/rolls"
    )

    said, landed = rolls.evidence

    assert said.quote == "Starts after #7 merges."
    assert landed.address == REPOSITORY.pull_request_url(number=7)


def test_only_an_item_that_says_nothing_else_is_repaired(
    findings: dict[FaultKind, list[Finding]],
):
    """
    Folded work whose notes hold a further sentence is a proposal, never a repair.
    """
    assert {
        finding.item: finding.repair
        for finding in findings[FaultKind.FOLDED_WORK_LANDED]
    } == {"bakery/hand-kneading": SafeRepair.RECORD_DONE, "bakery/scones": None}


# %% what was not looked at


def test_an_item_of_another_repository_is_listed_as_not_checked(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    An item whose work lands in a repository that is not read is not checked.
    """
    report = bakery.report(pull_requests=pull_requests)

    assert report.items_not_checked == ("bakery/delivery",)


def test_pull_requests_that_cannot_be_read_show_no_fault(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    Where GitHub does not answer, no fault its pull requests show is claimed.
    """
    failure = GitHubUnreachableError(
        method=HttpMethod.GET, path=REPOSITORY.api_path, reason="down"
    )
    pull_requests.read_failures[REPOSITORY] = failure

    report = bakery.report(pull_requests=pull_requests)

    assert report.pull_requests_not_read == str(failure)
    assert {finding.kind for finding in report.findings} == {
        FaultKind.LANDED_AS_ANOTHER_CHANGE,
        FaultKind.WAIT_IS_OVER,
        FaultKind.NAME_GONE,
        FaultKind.DROPPED_ITEM_KEPT,
        FaultKind.PLANNED_TWICE,
    }


# %% items for a reader


def test_the_items_most_like_a_later_change_are_given_to_a_reader(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    The items sharing the most telling words with a landed change come first.
    """
    report = bakery.check(pull_requests=pull_requests, reading_list_length=2).report(
        answers=PlanCheckAnswers()
    )

    assert {similar.item for similar in report.to_read} == {
        "bakery/mixer",
        "bakery/menu",
    }


# %% saying no


def test_a_report_said_no_to_is_not_made_again(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    A dismissed finding is left out of the next report, and nothing else is.
    """
    first, *others = bakery.report(pull_requests=pull_requests).findings

    report = bakery.check(pull_requests=pull_requests).report(
        answers=PlanCheckAnswers(dismissed=(first.fingerprint,))
    )

    assert report.findings == tuple(others)


def test_a_dismissal_is_kept_beside_the_earlier_ones(
    bakery: Bakery, monkeypatch: pytest.MonkeyPatch
):
    """
    Saying no adds to what the notes branch already holds.
    """
    monkeypatch.chdir(bakery.repository.project_root)
    dismiss("first")
    dismiss("second", "first")

    text = bakery.repository.published_file(
        path=PurePosixPath(PlanProjectLocation.PLAN_CHECK_ANSWERS)
    )

    assert PlanCheckAnswers.from_yaml(text=text).dismissed == ("first", "second")


# %% repairs


def bakery_items(*, bakery: Bakery) -> list[str]:
    """
    :param bakery: The project.
    :return: The ids of its bakery plan's items, as the notes remote holds them.
    """
    manifest_path = PlanDocument.MANIFEST.path_within_notes_branch(
        plan_identifier="bakery"
    )
    return [
        item.identifier
        for item in PlanManifest.from_yaml(
            text=bakery.repository.published_file(path=PurePosixPath(manifest_path))
        ).items
    ]


def test_a_safe_repair_drops_the_landed_item_in_one_commit(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    Only the item that is safe to repair leaves its plan, in a commit naming why.
    """
    check = bakery.check(pull_requests=pull_requests)
    report = check.report(answers=PlanCheckAnswers())
    before = [item.item.identifier for item in check.plans.items][:-2]

    messages = PlanRepairs(branch=bakery.notes_branch).save(
        findings=report.findings, items=check.open_items
    )

    assert len(messages) == 1
    assert "bakery/hand-kneading" in messages[0]
    assert bakery_items(bakery=bakery) == [
        identifier for identifier in before if identifier != "hand-kneading"
    ]


def test_an_item_changed_since_the_check_is_not_repaired(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    A repair of an item someone edited in the meantime is left out.
    """
    check = bakery.check(pull_requests=pull_requests)
    report = check.report(answers=PlanCheckAnswers())
    manifest_path = Path("bakery") / PlanDocument.MANIFEST
    written = dataset_files(directory=DatasetLocation.PLAN_CHECK.value / "notes")
    bakery.write_notes(
        files={
            ProjectLocation.PLANS / manifest_path: written[manifest_path].replace(
                "pull request, #7.", "pull request, #7, bar the salt."
            )
        }
    )

    messages = PlanRepairs(branch=bakery.notes_branch).save(
        findings=report.findings, items=check.open_items
    )

    assert messages == ()
    assert "hand-kneading" in bakery_items(bakery=bakery)


@pytest.mark.parametrize(("apply", "is_kept"), [(False, True), (True, False)])
def test_the_command_saves_only_when_told_to(
    bakery: Bakery,
    pull_requests: RecordedPullRequestSource,
    monkeypatch: pytest.MonkeyPatch,
    apply: bool,
    is_kept: bool,
):
    """
    Without ``--apply`` the notes stay as they were.
    """
    repository = bakery.repository
    repository.add_remote(name="origin", url=REPOSITORY.clone_url)
    monkeypatch.chdir(repository.project_root)
    monkeypatch.setattr(
        GitHubPullRequestSource,
        "from_environment",
        lambda **settings: pull_requests,
    )

    check_plans(apply=apply, default_branch_commit="HEAD")

    assert ("hand-kneading" in bakery_items(bakery=bakery)) is is_kept
