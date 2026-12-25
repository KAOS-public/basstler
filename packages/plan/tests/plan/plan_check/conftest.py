"""
A project whose default branch has overtaken its plans, and what GitHub says of it.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from basstler.git.commit import GitCommit
from basstler.git.personal_notes import PersonalNotesBranch
from basstler.github.account import GitHubAccount
from basstler.github.issue import AuthoredIssue
from basstler.github.pull_request_source import GitHubPullRequestSource
from basstler.github.pull_request_state import PullRequestRecord
from basstler.github.repository import PullRequestReference, Repository
from basstler.github.states import RestPullRequestState
from basstler.locations import ProjectLocation
from basstler.plan.model import ItemStatus, PlanDocument, PlanManifest
from basstler.plan.plan_check.answers import PlanCheckAnswers
from basstler.plan.plan_check.default_branch import DefaultBranch
from basstler.plan.plan_check.finding import Certainty, FaultKind, Finding
from basstler.plan.plan_check.plan_check import PlanCheck, PlanCheckReport
from basstler.plan.plan_check.written_plans import WrittenPlans
from basstler.shell_configuration import FetchedBranchReference
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.recorded_pull_requests import RecordedPullRequestSource
from basstler_testing.scratch_repository import ScratchRepository

# %% the project and its plans

DATASET = DatasetLocation.PLAN_CHECK.value
"""
The files of the project and its plans.
"""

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
    merged_at=FIRST_DAY + timedelta(days=60),
    merges_into_default_branch=True,
)
"""
A pull request merged into the default branch, after every text of the plans was
written.
"""

DAY_OF_CHECK = FIRST_DAY + timedelta(days=90)
"""
The day the plans are checked on.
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

    def write_plan(
        self,
        *,
        identifier: str,
        items: Sequence[Mapping[str, Any]],
        roadmap: str | None = None,
        **fields: Any,
    ) -> None:
        """
        :param identifier: The plan's id.
        :param items: The items' fields, in the manifest's keys; an item without an id,
            title or status is given one.
        :param roadmap: The plan's roadmap, none by default.
        :param fields: The plan's other fields, in the manifest's keys.
        """
        directory = ProjectLocation.PLANS / identifier
        manifest = PlanManifest(
            content={
                "id": identifier,
                "title": identifier,
                "default_repository": REPOSITORY.full_name,
                **fields,
                "items": [
                    {
                        "id": f"item-{number}",
                        "title": f"Item {number}",
                        "status": ItemStatus.NOT_STARTED.value,
                        **item,
                    }
                    for number, item in enumerate(items)
                ],
            }
        )
        files = {directory / PlanDocument.MANIFEST: manifest.text}
        if roadmap is not None:
            files[directory / PlanDocument.ROADMAP] = roadmap
        self.write_notes(files=files)

    def publish_branch(self, *, name: str, commit: str) -> None:
        """
        :param name: A branch's name on the project's remote.
        :param commit: The commit it is at. This clone does not follow it.
        """
        self.repository.run_git(
            "push", "--quiet", "origin", f"{commit}:refs/heads/{name}"
        )
        self.repository.run_git("update-ref", "-d", f"refs/remotes/origin/{name}")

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
            moment=DAY_OF_CHECK,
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

    def findings(
        self, *, pull_requests: RecordedPullRequestSource, kind: FaultKind
    ) -> tuple[Finding, ...]:
        """
        :param pull_requests: What GitHub says.
        :param kind: A kind of fault.
        :return: The faults of that kind the check finds.
        """
        return tuple(
            finding
            for finding in self.report(pull_requests=pull_requests).findings
            if finding.kind is kind
        )

    def certainty_by_notes(
        self,
        *,
        notes: Sequence[str],
        pull_requests: RecordedPullRequestSource,
        kind: FaultKind,
    ) -> dict[str, Certainty | None]:
        """
        :param notes: The notes of the items of a new plan, one item each.
        :param pull_requests: What GitHub says.
        :param kind: A kind of fault.
        :return: How sure the check is that an item with those notes has the fault,
            ``None`` where it finds none.
        """
        self.write_plan(identifier="counter", items=[{"notes": text} for text in notes])
        return self.certainty_by_counter_item(
            texts=notes, pull_requests=pull_requests, kind=kind
        )

    def certainty_by_counter_item(
        self,
        *,
        texts: Sequence[str],
        pull_requests: RecordedPullRequestSource,
        kind: FaultKind,
    ) -> dict[str, Certainty | None]:
        """
        :param texts: What tells apart the items of the plan ``counter``, in its order.
        :param pull_requests: What GitHub says.
        :param kind: A kind of fault.
        :return: How sure the check is that each item has the fault, ``None`` where it
            finds none.
        """
        certainties = {
            finding.part: finding.certainty
            for finding in self.findings(pull_requests=pull_requests, kind=kind)
        }
        return {
            text: certainties.get(f"counter/item-{number}")
            for number, text in enumerate(texts)
        }


# %% fixtures


def tracking_issue(*, number: int, title: str) -> AuthoredIssue:
    """
    :param number: The issue's number.
    :param title: Its title.
    :return: An open issue of the project.
    """
    return AuthoredIssue(
        number=number,
        url=REPOSITORY.issue_url(number=number),
        title=title,
        author=GitHubAccount(login="cook"),
        assignees=(),
    )


@pytest.fixture
def pull_requests() -> RecordedPullRequestSource:
    """
    :return: GitHub with two merged pull requests, an open and a closed one, and the
        open tracking issue of the ``bakery`` plan.
    """
    return RecordedPullRequestSource(
        records={
            PullRequestReference(repository=REPOSITORY, number=number): record
            for number, record in {
                5: LANDED,
                7: LANDED,
                8: PullRequestRecord(state=RestPullRequestState.OPEN),
                9: PullRequestRecord(state=RestPullRequestState.CLOSED),
                10: replace(LANDED, merges_into_default_branch=False),
            }.items()
        },
        issues={REPOSITORY: [tracking_issue(number=1, title="[plan-tracking] bakery")]},
    )


@pytest.fixture
def bakery(
    notes_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
) -> Bakery:
    """
    :return: The project, whose plans were written before its latest change landed.
    """
    notes_repository.serve_origin_as(clone_url=REPOSITORY.clone_url)
    bakery = Bakery(repository=notes_repository, monkeypatch=monkeypatch)
    bakery.commit(
        files=dataset_files(directory=DATASET / "project-before"), message="Open"
    )
    bakery.write_notes(files=plan_files(directory=DATASET / "earlier-notes"))
    bakery.write_notes(files=plan_files(directory=DATASET / "notes"))
    notes_repository.run_git("checkout", "--quiet", "-b", "dough-mixer")
    bakery.commit(
        files=dataset_files(directory=DATASET / "project-after"),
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
def command_line(
    bakery: Bakery,
    pull_requests: RecordedPullRequestSource,
    monkeypatch: pytest.MonkeyPatch,
) -> Bakery:
    """
    :return: The project as the ``plan-check`` commands meet it, run from its clone with
        GitHub answering what it says there.
    """
    monkeypatch.chdir(bakery.repository.project_root)
    monkeypatch.setattr(
        GitHubPullRequestSource, "from_environment", lambda **settings: pull_requests
    )
    return bakery
