"""
Tests for the one command that makes the owner's day: its steps, where it stops, and
that a second run on the same data changes nothing.
"""

from __future__ import annotations

import json
import socket
import sys
import threading
import time
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from functools import cached_property, partial
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml
from pydantic import ValidationError

from basstler.git.commands import GitCommandRunner
from basstler.github.client import GitHubFullClient
from basstler.github.pull_request_source import GitHubPullRequestSource
from basstler.github.remembering_client import RememberingGitHubClient
from basstler.github.repository import Repository
from basstler.locations import ProjectLocation
from basstler.plan.dependencies import ItemReference, PlanReference
from basstler.plan.model import ItemStatus, PlanDocument
from basstler.plan_site import local_build, local_morning
from basstler.plan_site.__main__ import SiteFile
from basstler.plan_site.build_progress import (
    BuildProgress,
    BuildProgressReader,
    BuildStep,
    ProgressLines,
    ProgressReader,
    ProgressTeller,
    StepProgress,
)
from basstler.plan_site.daily_list import DailyList
from basstler.plan_site.daily_page.facts import PageFacts
from basstler.plan_site.exceptions import RegistryFileMissing
from basstler.plan_site.hub import PlanHub, SiteAddress
from basstler.plan_site.local_build import SubprocessSiteBuild
from basstler.plan_site.local_morning import MorningSiteBuild
from basstler.plan_site.local_repositories import RepositorySelection
from basstler.plan_site.local_site import NoConnectionFailure
from basstler.plan_site.locations import PrivateFolderLocation, SiteProjectLocation
from basstler.plan_site.morning import Morning, MorningStep
from basstler.plan_site.morning_settings import MorningSettings
from basstler.plan_site.private_day.answer_desk import AnswerDesk, PostedAnswer
from basstler.plan_site.private_day.day_chooser import (
    RefreshedDay,
    RefreshedDayChooser,
)
from basstler.plan_site.private_day.offered_answers import AnyOfferedAnswer
from basstler.plan_site.private_day.private_day import PrivateDay
from basstler.plan_site.private_day.private_day_panel import PrivateDayAttribute
from basstler.plan_site.private_day.private_place import PrivateDayFolder
from basstler.plan_site.private_day.private_task import PrivateTask
from basstler.plan_site.private_day.task_actions import (
    ActionLabel,
    QuestionToAnswer,
    QuietLabel,
)
from basstler.plan_site.recommender_command import recommender_app
from basstler.recommender.exceptions import PrivateFolderMissing
from basstler.recommender.extra_work import ExtraWork
from basstler.recommender.locations import (
    PrivateInputFile,
    RecommenderProjectLocation,
)
from basstler.recommender.observations import Observations
from basstler.recommender.outside_work import (
    OutsideWork,
    OutsideWorks,
    OutsideWorkState,
)
from basstler.recommender.page_document import PageCollection
from basstler.recommender.page_words import WORDS_BY_NO_ANSWER_REASON
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.private_files import AnsweredFiles
from basstler.recommender.private_inputs import (
    Beneficiary,
    BenefitJudgement,
    BenefitJudgements,
    BenefitSize,
    EvidenceBasis,
)
from basstler.recommender.session_judgements import NoAnswerReason
from basstler.recommender.work_reference import PlanReferenceText
from basstler.recommender.work_task import TaskKind
from basstler.shell_configuration import PersonalNotesSetting
from basstler.text_file import TextFile
from basstler_testing.claude_stand_in import ClaudeStandIn
from basstler_testing.constants.paths import DailyListDataset, PriorityPolicyFile
from basstler_testing.constants.site import SiteSampleText
from basstler_testing.executable_stubs import NEEDS_SCRIPT_AS_EXECUTABLE
from basstler_testing.manifest_builders import manifest_item, minimal_plan
from basstler_testing.password_wanting_server import PasswordWantingServer
from basstler_testing.password_window import PasswordWindow
from basstler_testing.recorded_pull_requests import RecordedPullRequestSource

from .work_observation.dated_repository import DatedRepository

REGISTRY = Repository(owner="owner", name="registry")
"""
The repository whose notes hold the hub file, the policy and the one plan.
"""

MADE_AT = datetime(2030, 1, 21, 5, tzinfo=UTC)
"""
When the first morning runs.
"""

POLICY_TEXT = TextFile(path=PriorityPolicyFile.MORNING.value).read()
"""
The policy the owner keeps.
"""

GARDEN_PLAN = "garden"
"""
The plan's id.
"""

GARDEN_MANIFEST = ProjectLocation.PLANS / GARDEN_PLAN / PlanDocument.MANIFEST
"""
Where the notes keep it.
"""

ITEM_TITLES = {
    "raised-beds": "Build the raised beds",
    "fence": "Mend the fence",
    "plum-tree": "Plant the plum tree",
}
"""
The title of each of its items by the item's id, each ready to start.
"""

SITE_OPTIONS = ("--site-url", SiteSampleText.SITE_URL.value)
"""
The address every built site is given.
"""

PICKING = OutsideWork(
    work=ItemReference(
        notes_repository=REGISTRY, plan_id="orchard", item_identifier="apples"
    ),
    title="Pick the apples",
    task_kind=TaskKind.BUILD,
    focus_area_name=PriorityPolicy.from_yaml(text=POLICY_TEXT).focus_area_names[-1],
    state=OutsideWorkState.IDEA,
)
"""
Work no repository shows, which only the gardener can say is done.
"""

# %% the world a morning runs in


@dataclass(frozen=True, kw_only=True)
class GardenMorning:
    """
    The notes of an invented gardener and their private folder.
    """

    folder: Path
    """
    The folder everything is in.
    """

    @property
    def remote_root(self) -> Path:
        """
        The folder standing in for GitHub.
        """
        return self.folder / "remotes"

    @property
    def site_directory(self) -> Path:
        """
        Where the site is built.
        """
        return self.folder / "site"

    @property
    def place(self) -> PrivateDayFolder:
        """
        The gardener's private folder.
        """
        return PrivateDayFolder(private_folder=self.folder / "private")

    @property
    def morning(self) -> Morning:
        """
        The first morning.
        """
        return Morning(
            place=self.place,
            selection=RepositorySelection(
                registry=REGISTRY,
                narrowed_to=(REGISTRY,),
                remote_root=str(self.remote_root),
            ),
            address=SiteAddress(site_url=SiteSampleText.SITE_URL.value),
            site_directory=self.site_directory,
            made_at=MADE_AT,
        )

    @property
    def page(self) -> str:
        """
        The hub page as built.
        """
        return TextFile(path=self.site_directory / SiteFile.PAGE).read()

    @property
    def options(self) -> tuple[str, ...]:
        """
        What the commands are given to run in this world.
        """
        return (
            *("--private-folder", self.place.private_folder.as_posix()),
            *("--registry", str(REGISTRY)),
            *("--repository", str(REGISTRY)),
            *("--remote-root", self.remote_root.as_posix()),
        )

    def ordinary_page(self) -> str:
        """
        :return: The hub page of a site built without making the day anew.
        """
        output = self.folder / "later"
        local_build.app(
            [*self.options, *SITE_OPTIONS, *("--output", output.as_posix())],
            result_action="return_value",
        )
        return TextFile(path=output / SiteFile.PAGE).read()

    @staticmethod
    def manifest_text(*, finished_item: str | None = None) -> str:
        """
        :param finished_item: The item that is done, ``None`` while none is.
        :return: The gardener's plan.
        """
        *_, last_area = PriorityPolicy.from_yaml(text=POLICY_TEXT).focus_area_names
        items = [
            manifest_item(
                identifier,
                title=title,
                **(
                    {"status": ItemStatus.DONE.value}
                    if identifier == finished_item
                    else {}
                ),
            )
            for identifier, title in ITEM_TITLES.items()
        ]
        return yaml.safe_dump(
            minimal_plan(id=GARDEN_PLAN, focus=[last_area], items=items)
        )

    def finish(self, *, item_identifier: str) -> None:
        """
        :param item_identifier: An item the published notes call done from now on.
        """
        directory = Path(REGISTRY.clone_url_under(root=self.remote_root.as_posix()))
        DatedRepository(
            repository=REGISTRY, git=GitCommandRunner(working_directory=directory)
        ).commit(
            subject="Finish some of it",
            day=MADE_AT.date(),
            files={GARDEN_MANIFEST: self.manifest_text(finished_item=item_identifier)},
        )

    def publish(self, *, left_out: Iterable[Path] = ()) -> None:
        """
        :param left_out: The files the gardener's notes lack.
        """
        files = {
            RecommenderProjectLocation.PRIORITY_POLICY.value: POLICY_TEXT,
            SiteProjectLocation.PLAN_HUB.value: PlanHub(
                registry=str(REGISTRY), repositories=[str(REGISTRY)]
            ).to_text(),
            GARDEN_MANIFEST: self.manifest_text(),
        }
        notes = DatedRepository.create_under(
            remote_root=self.remote_root, repository=REGISTRY
        )
        notes.commit(subject="Begin the garden", day=MADE_AT.date())
        notes.start_branch(branch_name=PersonalNotesSetting.BRANCH.default)
        notes.commit(
            subject="Plan the garden",
            day=MADE_AT.date(),
            files={path: text for path, text in files.items() if path not in left_out},
        )

    def judge_items(
        self, *, left_out: Iterable[str] = (), others: Iterable[ItemReference] = ()
    ) -> None:
        """
        Say in the private folder that every item helps.

        :param left_out: The items nobody judged.
        :param others: Other work that helps.
        """
        items = (
            ItemReference(
                notes_repository=REGISTRY,
                plan_id=GARDEN_PLAN,
                item_identifier=identifier,
            )
            for identifier in ITEM_TITLES
            if identifier not in left_out
        )
        BenefitJudgements(
            judgements=tuple(
                BenefitJudgement(
                    work=work,
                    beneficiary=Beneficiary.DAILY_WORK,
                    size=BenefitSize.SOME,
                    basis=EvidenceBasis.MEASURED,
                    reason="The garden needs it in spring.",
                    counter_argument="It could wait a year.",
                )
                for work in (*items, *others)
            )
        ).write_to(folder=self.place.private_folder)


@pytest.fixture
def garden(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> GardenMorning:
    """
    The gardener's world, before their notes are published.
    """
    monkeypatch.setattr(
        GitHubPullRequestSource,
        "from_environment",
        lambda **_: RecordedPullRequestSource(),
    )
    ClaudeStandIn.take_off_path(monkeypatch=monkeypatch)
    garden = GardenMorning(folder=tmp_path)
    garden.place.private_folder.mkdir()
    garden.judge_items()
    return garden


@pytest.fixture
def published_garden(garden: GardenMorning) -> GardenMorning:
    """
    The gardener's world with all their notes.
    """
    garden.publish()
    return garden


def titles_of(day: PrivateDay) -> set[str]:
    """
    :param day: A day.
    :return: The full title of each of its tasks.
    """
    return {task.full_title for task in day.tasks}


# %% the steps


def test_a_morning_puts_the_day_on_the_hub_page(published_garden: GardenMorning):
    """
    Every ready item is on it, and the folder holds the day for the next page.
    """
    published_garden.morning.run()

    day = published_garden.place.read_day()
    assert titles_of(day) == set(ITEM_TITLES.values())
    assert [
        title for title in ITEM_TITLES.values() if title not in published_garden.page
    ] == []


def test_an_answer_counts_for_the_list_made_after_it(published_garden: GardenMorning):
    """
    The task put off is collected before the new list is made, which leaves it out.
    """
    published_garden.morning.run()
    place = published_garden.place
    put_off = place.read_day().today[0]
    [later] = [answer for answer in put_off.answers if answer.label == QuietLabel.LATER]
    AnswerDesk(place=place, clock=lambda: MADE_AT + timedelta(hours=1)).take(
        posted=PostedAnswer(answer=later.identifier)
    )

    replace(published_garden.morning, made_at=MADE_AT + timedelta(hours=2)).run()

    snoozed = AnsweredFiles.read_from(folder=place.private_folder).snoozed
    assert [entry.work for entry in snoozed.works] == [put_off.work]
    assert titles_of(place.read_day()) == set(ITEM_TITLES.values()) - {
        put_off.full_title
    }


def test_the_steps_of_a_morning_read_github_through_one_client(
    published_garden: GardenMorning, monkeypatch: pytest.MonkeyPatch
):
    """
    Which remembers, so that none of them asks what another did.
    """
    clients = []

    def source_reading_through(*, client: GitHubFullClient, **_: bool):
        """
        Note *client*.
        """
        clients.append(client)
        return RecordedPullRequestSource()

    monkeypatch.setattr(
        GitHubPullRequestSource, "from_environment", source_reading_through
    )
    morning = published_garden.morning

    morning.run()

    assert isinstance(morning.github, RememberingGitHubClient)
    assert len(clients) > 1
    assert all(client is morning.github for client in clients)


def test_a_day_can_be_chosen_again_from_what_a_morning_leaves(
    published_garden: GardenMorning,
):
    """
    Without an answer it is the same day.
    """
    published_garden.morning.run()
    place = published_garden.place
    before = place.read_day()

    assert RefreshedDayChooser(place=place).choose()

    assert place.read_day() == before


@pytest.mark.parametrize(
    ("last_look", "look_after"),
    [
        (None, MADE_AT),
        (MADE_AT - timedelta(hours=23), MADE_AT - timedelta(hours=23)),
        (MADE_AT - timedelta(hours=25), MADE_AT),
    ],
    ids=["never", "within a day", "older than a day"],
)
def test_the_state_is_looked_at_when_it_is_older_than_a_day(
    published_garden: GardenMorning,
    last_look: datetime | None,
    look_after: datetime,
):
    """
    A fresh state stays as it is.
    """
    folder = published_garden.place.private_folder
    Observations(made_at=last_look).write_to(folder=folder)

    published_garden.morning.run()

    assert Observations.read_from(folder=folder).made_at == look_after


def test_a_second_run_of_the_day_sees_that_listed_work_is_done(
    published_garden: GardenMorning,
):
    """
    While everything else stays as the first run saw it.
    """
    published_garden.morning.run()
    published_garden.finish(item_identifier="fence")

    replace(published_garden.morning, made_at=MADE_AT + timedelta(hours=2)).run()

    seen = Observations.read_from(folder=published_garden.place.private_folder)
    assert [
        work.work.item_identifier for work in seen.works if work.certain_end is not None
    ] == ["fence"]
    assert seen.made_at == MADE_AT


def test_a_policy_in_the_private_folder_goes_before_the_registrys(
    garden: GardenMorning,
):
    """
    The owner may order by rules nobody else reads.
    """
    garden.publish(left_out=[RecommenderProjectLocation.PRIORITY_POLICY])
    own = garden.place.private_folder / PrivateFolderLocation.PRIORITY_POLICY
    TextFile(path=own).write(text=POLICY_TEXT)

    garden.morning.run()

    assert titles_of(garden.place.read_day()) == set(ITEM_TITLES.values())


def test_a_day_without_any_work_asks_for_a_next_step(garden: GardenMorning):
    """
    The list is never empty, and its last resort is on the page too.
    """
    garden.publish(left_out=[GARDEN_MANIFEST])
    policy = PriorityPolicy.from_yaml(text=POLICY_TEXT)

    garden.morning.run()

    [task] = garden.place.read_day().today
    assert task.work == ExtraWork.next_step_under(policy=policy).reference


def test_the_settings_read_back_from_what_they_are_written_as():
    """
    The dataset's file holds something of each kind, which its JSON form keeps.
    """
    read = MorningSettings.read_from(folder=DailyListDataset.PRIVATE_FOLDER.value)

    assert read != MorningSettings()
    assert MorningSettings.from_json(data=read.to_json()) == read


# %% new work


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_new_work_is_judged_before_the_list_is_chosen(
    published_garden: GardenMorning, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    Only what the session finds useful is listed; the fence helps nobody.
    """
    folder = published_garden.place.private_folder
    BenefitJudgements().write_to(folder=folder)
    stand_in = ClaudeStandIn.put_on_path(parent=tmp_path, monkeypatch=monkeypatch)
    plan = PlanReference(notes_repository=REGISTRY, plan_id=GARDEN_PLAN)
    names = {
        PlanReferenceText().write(owned=plan): BenefitSize.NONE,
        **{
            f"{REGISTRY}:{GARDEN_PLAN}/{identifier}": (
                BenefitSize.NONE if identifier == "fence" else BenefitSize.SOME
            )
            for identifier in ITEM_TITLES
        },
    }
    stand_in.answer(
        pieces=[
            {
                "work": name,
                "sizes": [
                    {"beneficiary": beneficiary, "size": size}
                    for beneficiary in Beneficiary
                ],
                "reason": "Your garden gives more.",
                "counter_argument": "It could wait a year.",
            }
            for name, size in names.items()
        ]
    )

    published_garden.morning.run()

    assert stand_in.names_asked_about == list(names)
    day = published_garden.place.read_day()
    assert titles_of(day) == set(ITEM_TITLES.values()) - {ITEM_TITLES["fence"]}
    assert day.new_work_text is None


@pytest.mark.parametrize(
    ("answer", "why"),
    [
        (None, WORDS_BY_NO_ANSWER_REASON[NoAnswerReason.NO_PROGRAM]),
        pytest.param(
            "Please run /login",
            f"{WORDS_BY_NO_ANSWER_REASON[NoAnswerReason.REFUSED]} (Please run /login)",
            marks=NEEDS_SCRIPT_AS_EXECUTABLE,
        ),
    ],
    ids=["no program", "an error"],
)
def test_the_day_is_made_without_judgements_and_the_page_says_why(
    published_garden: GardenMorning,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    answer: str | None,
    why: str,
):
    """
    Of the plan and its items; the day asks about one of them, as it always did.
    """
    BenefitJudgements().write_to(folder=published_garden.place.private_folder)
    if answer is not None:
        ClaudeStandIn.put_on_path(parent=tmp_path, monkeypatch=monkeypatch).refuse(
            saying=answer
        )

    published_garden.morning.run()

    line = f"{len(ITEM_TITLES) + 1} pieces of new work not judged today: {why}."
    assert published_garden.place.read_day().new_work_text == line
    assert line in published_garden.page
    [asked] = published_garden.place.read_day().today
    assert asked.full_title in ITEM_TITLES.values()


# %% where it stops


def write_broken(name: PrivateInputFile) -> Callable[[GardenMorning], None]:
    """
    :param name: A private file.
    :return: What publishes the notes and leaves that file broken.
    """

    def write(garden: GardenMorning) -> None:
        """
        :param garden: The world.
        """
        garden.publish()
        TextFile(path=garden.place.private_folder / name).write(text="[")

    return write


def leave_out_hub_file(garden: GardenMorning) -> None:
    """
    :param garden: The world, whose notes get no hub file.
    """
    garden.publish(left_out=[SiteProjectLocation.PLAN_HUB])


@pytest.mark.parametrize(
    ("break_something", "error_type", "step"),
    [
        (
            write_broken(PrivateInputFile.SNOOZED),
            ValidationError,
            MorningStep.COLLECT_ANSWERS,
        ),
        (leave_out_hub_file, RegistryFileMissing, MorningStep.LOOK_AT_STATE),
        (
            write_broken(PrivateInputFile.WEIGHTS),
            ValidationError,
            MorningStep.CHOOSE_LIST,
        ),
        (
            write_broken(PrivateInputFile.SHORT_TEXTS),
            ValidationError,
            MorningStep.MAKE_PAGE,
        ),
    ],
    ids=["a broken answer file", "no hub file", "broken weights", "broken texts"],
)
def test_a_morning_stops_at_the_first_step_that_fails_which_it_named(
    garden: GardenMorning,
    capsys: pytest.CaptureFixture[str],
    break_something: Callable[[GardenMorning], None],
    error_type: type[Exception],
    step: MorningStep,
):
    """
    The step's own error goes through, and no day is made.
    """
    break_something(garden)

    with pytest.raises(error_type):
        garden.morning.run()

    assert MorningStep.last_begun_in(output=capsys.readouterr().out) is step
    assert garden.place.read_day() is None


def test_a_missing_private_folder_is_named_and_not_made(garden: GardenMorning):
    """
    A mistyped path would otherwise start an empty folder.
    """
    garden.publish()
    mistyped = garden.folder / "mistyped"

    with pytest.raises(PrivateFolderMissing) as missing:
        replace(garden.morning, place=PrivateDayFolder(private_folder=mistyped)).run()

    assert missing.value.folder == mistyped
    assert not mistyped.exists()


# %% the same data again


def test_a_second_morning_on_the_same_data_makes_the_same_page(
    published_garden: GardenMorning,
):
    """
    Byte for byte: only the moment of the run may tell two pages apart.
    """
    published_garden.morning.run()
    first = published_garden.page

    published_garden.morning.run()

    assert published_garden.page == first


# %% the commands


def test_the_terminal_command_writes_the_day_as_one_file(
    published_garden: GardenMorning,
):
    """
    Without the buttons that need something to keep an answer; the folder keeps the day
    for the local site, which has them.
    """
    output = published_garden.folder / "day.html"

    recommender_app(
        ["morning", *published_garden.options, "--output", output.as_posix()],
        result_action="return_value",
    )

    page = TextFile(path=output).read()
    assert [title for title in ITEM_TITLES.values() if title not in page] == []
    assert f'{PrivateDayAttribute.ANSWER}="' not in page
    assert published_garden.place.read_day() is not None


def test_the_terminal_command_reads_the_mornings_files_once(
    published_garden: GardenMorning, monkeypatch: pytest.MonkeyPatch
):
    """
    The day that is kept and the file come from one reading.
    """
    readings = []
    read_files = PageFacts.from_files

    def counted_reading(**files: Any) -> PageFacts:
        """
        :param files: What the facts are read from.
        :return: The facts.
        """
        readings.append(files)
        return read_files(**files)

    monkeypatch.setattr(PageFacts, "from_files", counted_reading)
    output = published_garden.folder / "day.html"

    recommender_app(
        ["morning", *published_garden.options, "--output", output.as_posix()],
        result_action="return_value",
    )

    assert len(readings) == 1


def test_the_terminal_command_writes_the_same_file_again(
    published_garden: GardenMorning,
):
    """
    Two runs told the same moment.
    """
    pages = []
    for name in ("first.html", "second.html"):
        output = published_garden.folder / name
        recommender_app(
            [
                *("morning", *published_garden.options),
                *("--output", output.as_posix(), "--made-at", MADE_AT.isoformat()),
            ],
            result_action="return_value",
        )
        pages.append(TextFile(path=output).read())

    assert pages[0] == pages[1]


def test_a_refresh_that_fails_names_the_step_that_was_under_way(
    published_garden: GardenMorning,
):
    """
    Before the error itself.
    """
    broken = published_garden.place.private_folder / PrivateInputFile.SNOOZED
    TextFile(path=broken).write(text="[")
    refresh = MorningSiteBuild(
        command=(
            *(sys.executable, "-m", local_morning.__name__),
            *published_garden.options,
            *SITE_OPTIONS,
        )
    )

    first_line, *reason = refresh.build(
        output=published_garden.site_directory
    ).splitlines()

    assert first_line == f"{MorningStep.COLLECT_ANSWERS} failed:"
    assert reason


def test_a_refresh_that_never_began_a_step_reports_only_its_error(tmp_path: Path):
    """
    Such as options the command does not know.
    """
    refresh = MorningSiteBuild(
        command=(sys.executable, "-m", "basstler.no_such_module")
    )
    build = SubprocessSiteBuild(command=refresh.command)

    assert refresh.build(output=tmp_path) == build.build(output=tmp_path)


def test_a_refresh_of_the_local_site_makes_the_day_anew(
    published_garden: GardenMorning,
):
    """
    The build it runs leaves a whole site, whose hub page shows the day.
    """
    local_morning.app(
        [
            *published_garden.options,
            *SITE_OPTIONS,
            *("--output", published_garden.site_directory.as_posix()),
        ],
        result_action="return_value",
    )

    assert f'{PrivateDayAttribute.ANSWER}="' in published_garden.page


# %% telling how far a morning is

LOCKED = Repository(owner="owner", name="locked")
"""
A repository that wants a password.
"""


@dataclass(kw_only=True)
class FollowedBuilds(BuildProgressReader):
    """
    Keeps what it is told.
    """

    states: list[BuildProgress] = field(default_factory=list)
    """
    Every state, first first.
    """

    failures: list[str | None] = field(default_factory=list)
    """
    How each build ended.
    """

    def show(self, *, progress: BuildProgress) -> None:
        self.states.append(progress)

    def finish(self, *, failure: str | None) -> None:
        self.failures.append(failure)


@pytest.fixture
def locked_repository(
    published_garden: GardenMorning, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Repository]:
    """
    The repository git is asked for a password for, in the gardener's world.
    """
    window = PasswordWindow.put_in_place(
        folder=published_garden.folder, monkeypatch=monkeypatch
    )
    clone_url = LOCKED.clone_url_under(root=published_garden.remote_root.as_posix())
    with PasswordWantingServer.answering() as server:
        monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
        monkeypatch.setenv("GIT_CONFIG_KEY_0", f"url.{server.address}/.insteadOf")
        monkeypatch.setenv("GIT_CONFIG_VALUE_0", clone_url)
        yield LOCKED
    assert not window.was_opened


def test_a_morning_tells_each_step_and_goes_on_without_what_wants_a_password(
    published_garden: GardenMorning,
    locked_repository: Repository,
    capsys: pytest.CaptureFixture[str],
):
    """
    With how many repositories and plans there are.
    """
    local_morning.app(
        [
            *published_garden.options,
            *("--repository", str(locked_repository)),
            *SITE_OPTIONS,
            *("--output", published_garden.site_directory.as_posix()),
        ],
        result_action="return_value",
    )

    lines = capsys.readouterr().out.splitlines()
    states = [ProgressLines().progress_in(line=line) for line in lines]
    last = [state for state in states if state is not None][-1]
    count_by_step = {
        step.description: (step.done_count, step.total_count) for step in last.steps
    }
    assert list(count_by_step) == [
        MorningStep.COLLECT_ANSWERS,
        MorningStep.LOOK_AT_STATE,
        # The policy was read with the answers already.
        *(step for step in BuildStep if step is not BuildStep.READ_POLICY),
        MorningStep.JUDGE_NEW_WORK,
        MorningStep.CHOOSE_LIST,
        MorningStep.MAKE_PAGE,
    ]
    assert count_by_step[BuildStep.LIST_REPOSITORIES] == (2, None)
    assert count_by_step[BuildStep.FETCH_PLANS] == (2, 2)
    assert count_by_step[BuildStep.WRITE_PLAN_PAGES] == (1, 1)
    assert last.running_step is None
    reason_by_name = {source.name: source.reason for source in last.unread_sources}
    assert "terminal prompts disabled" in reason_by_name[locked_repository.full_name]
    assert REGISTRY.full_name not in reason_by_name
    assert next(iter(ITEM_TITLES.values())) in published_garden.page


def test_the_readers_follow_a_build_in_a_process_of_its_own(
    published_garden: GardenMorning,
):
    """
    Step by step and to its end, whose failure is the one the build reports.
    """
    broken = published_garden.place.private_folder / PrivateInputFile.SNOOZED
    TextFile(path=broken).write(text="[")
    followed = FollowedBuilds()
    refresh = MorningSiteBuild(
        command=(
            *(sys.executable, "-m", local_morning.__name__),
            *published_garden.options,
            *SITE_OPTIONS,
        ),
        progress_readers=(followed,),
    )

    failure = refresh.build(output=published_garden.site_directory)

    assert followed.states[-1].running_step == StepProgress(
        description=MorningStep.COLLECT_ANSWERS.value
    )
    assert followed.failures == [failure]
    assert ProgressLines().opening not in failure


# %% without a connection


@pytest.fixture
def unconnected_garden(
    garden: GardenMorning, monkeypatch: pytest.MonkeyPatch
) -> GardenMorning:
    """
    The gardener's world with a policy of their own, where nothing answers for GitHub.
    """
    TextFile(
        path=garden.place.private_folder / PrivateFolderLocation.PRIORITY_POLICY
    ).write(text=POLICY_TEXT)
    with socket.create_server(("127.0.0.1", 0)) as server:
        closed_port = server.getsockname()[1]
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv(
        "GIT_CONFIG_KEY_0", f"url.http://127.0.0.1:{closed_port}/.insteadOf"
    )
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", f"{garden.remote_root.as_posix()}/")
    return garden


@pytest.mark.parametrize(
    ("command_module", "kind"),
    [(local_build, SubprocessSiteBuild), (local_morning, MorningSiteBuild)],
    ids=["the site alone", "the day"],
)
def test_a_build_without_a_connection_says_that_this_was_missing(
    unconnected_garden: GardenMorning,
    command_module: ModuleType,
    kind: type[SubprocessSiteBuild],
):
    """
    Whoever asked for it can ask again a little later.
    """
    build = kind(
        command=(
            *(sys.executable, "-m", command_module.__name__),
            *unconnected_garden.options,
            *SITE_OPTIONS,
        )
    )

    failure = build.build(output=unconnected_garden.site_directory)

    assert isinstance(failure, NoConnectionFailure)


def test_a_repository_that_is_not_there_is_no_missing_connection(
    garden: GardenMorning,
):
    """
    Asking again a little later would change nothing.
    """
    build = MorningSiteBuild(
        command=(
            *(sys.executable, "-m", local_morning.__name__),
            *garden.options,
            *SITE_OPTIONS,
        )
    )

    failure = build.build(output=garden.site_directory)

    assert str(REGISTRY) in failure
    assert not isinstance(failure, NoConnectionFailure)


# %% ordinary builds


@pytest.mark.parametrize("is_day_made", [True, False])
def test_an_ordinary_build_shows_the_day_last_made(
    published_garden: GardenMorning, is_day_made: bool
):
    """
    Before the first morning it shows what every reader of the site sees.
    """
    if is_day_made:
        published_garden.morning.run()

    page = published_garden.ordinary_page()

    assert (f'{PrivateDayAttribute.ANSWER}="' in page) is is_day_made


@pytest.mark.parametrize(
    "stamp",
    [{}, {"day_shape_digest": "of another release"}],
    ids=["no shape", "another shape"],
)
def test_a_day_kept_by_another_release_counts_as_none_until_the_next_morning(
    published_garden: GardenMorning, stamp: dict[str, str]
):
    """
    The page answers without it, and the morning replaces it.
    """
    published_garden.morning.run()
    place = published_garden.place
    old_day = place.read_day().to_json()
    del old_day["snooze_days"]
    TextFile(path=place.private_folder / PrivateFolderLocation.DAY).write(
        text=json.dumps({**old_day, **stamp, "day_content": old_day})
    )

    assert f'{PrivateDayAttribute.ANSWER}="' not in published_garden.ordinary_page()

    published_garden.morning.run()

    assert titles_of(place.read_day()) == set(ITEM_TITLES.values())


def test_what_the_private_folder_says_of_mornings_is_used(
    published_garden: GardenMorning,
):
    """
    The day begins where the owner is: Monday evening in Europe is Tuesday in Tokyo.
    """
    folder = published_garden.place.private_folder
    TextFile(path=folder / PrivateInputFile.MORNING).write(
        text=json.dumps({"time_zone": "Asia/Tokyo"})
    )
    late = MADE_AT.replace(hour=20)

    replace(published_garden.morning, made_at=late).run()

    assert published_garden.place.read_day().day == (late + timedelta(days=1)).date()


@pytest.fixture
def computer_in_tokyo() -> Iterator[None]:
    """
    A computer whose clock shows the time in Tokyo.
    """
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("TZ", "JST-9")
        time.tzset()
        yield
    time.tzset()


@pytest.mark.skipif(sys.platform == "win32", reason="Windows cannot change it for one")
def test_without_a_time_zone_the_day_begins_where_the_computer_is(
    computer_in_tokyo: None, published_garden: GardenMorning
):
    """
    Monday evening in Europe is Tuesday there.
    """
    late = MADE_AT.replace(hour=20)

    replace(published_garden.morning, made_at=late).run()

    assert published_garden.place.read_day().day == (late + timedelta(days=1)).date()


# %% answers given while the next day is made


@dataclass(frozen=True, kw_only=True)
class NextMorning:
    """
    The gardener's second morning, on whose page of the day before somebody presses.
    """

    garden: GardenMorning
    """
    The gardener's world after the first morning.
    """

    made_at: datetime = MADE_AT + timedelta(days=1)
    """
    When it runs.
    """

    def run(self) -> None:
        """
        Make the second day.
        """
        replace(self.garden.morning, made_at=self.made_at).run()

    def press_later(
        self, *, task: PrivateTask, undone: bool = False, made_ago: timedelta
    ) -> None:
        """
        :param task: A task of the first day.
        :param undone: Whether Undo is pressed instead.
        :param made_ago: How long after the second morning began, before it if negative.
        """
        [later] = [
            answer for answer in task.answers if answer.label == QuietLabel.LATER
        ]
        line = self.desk(since=made_ago).take(
            posted=PostedAnswer(answer=later.identifier, undone=undone)
        )
        assert line is not None

    def desk(self, *, since: timedelta = timedelta()) -> AnswerDesk:
        """
        :param since: How long after the second morning began.
        :return: What takes the answers then.
        """
        return AnswerDesk(place=self.garden.place, clock=lambda: self.made_at + since)


@pytest.fixture
def next_morning(published_garden: GardenMorning) -> NextMorning:
    """
    The second morning, before it runs.
    """
    published_garden.morning.run()
    return NextMorning(garden=published_garden)


def during_judging(monkeypatch: pytest.MonkeyPatch, press: Callable[[], None]) -> None:
    """
    :param press: What somebody does while new work is judged.
    """
    monkeypatch.setattr(Morning, "_judge_new_work", lambda self, *, site: press())


def test_an_answer_given_while_the_next_day_is_made_holds_on_it(
    next_morning: NextMorning, monkeypatch: pytest.MonkeyPatch
):
    """
    Though its button belongs to the day before.
    """
    place = next_morning.garden.place
    put_off = place.read_day().today[0]
    minute = timedelta(minutes=1)
    during_judging(
        monkeypatch, lambda: next_morning.press_later(task=put_off, made_ago=minute)
    )

    next_morning.run()

    day = place.read_day()
    assert day.day == next_morning.made_at.date()
    assert put_off.full_title not in titles_of(day)
    [standing] = next_morning.desk().standing_answers
    assert standing.work == put_off.written_name
    assert put_off.full_title not in next_morning.garden.page


def test_undo_while_the_next_day_is_made_holds_on_it(
    next_morning: NextMorning, monkeypatch: pytest.MonkeyPatch
):
    """
    Of an answer given the day before, which the morning had collected already.
    """
    place = next_morning.garden.place
    put_off = place.read_day().today[0]
    next_morning.press_later(task=put_off, made_ago=-timedelta(hours=1))
    assert RefreshedDayChooser(place=place).choose()
    during_judging(
        monkeypatch,
        lambda: next_morning.press_later(
            task=put_off, undone=True, made_ago=timedelta(minutes=1)
        ),
    )

    next_morning.run()

    assert put_off.full_title in titles_of(place.read_day())
    assert next_morning.desk().standing_answers == ()


@pytest.mark.parametrize("is_undone", [False, True])
def test_an_answer_on_a_page_of_the_day_before_holds_once_the_new_day_is_there(
    next_morning: NextMorning, is_undone: bool
):
    """
    Until that page is loaded again, its buttons still work.
    """
    place = next_morning.garden.place
    put_off = place.read_day().today[0]
    next_morning.run()
    next_morning.press_later(task=put_off, made_ago=timedelta(minutes=1))
    if is_undone:
        next_morning.press_later(
            task=put_off, made_ago=timedelta(minutes=2), undone=True
        )

    assert RefreshedDayChooser(place=place).choose()

    assert (put_off.full_title in titles_of(place.read_day())) is is_undone
    standing = next_morning.desk().standing_answers
    assert [answer.work for answer in standing] == (
        [] if is_undone else [put_off.written_name]
    )


def test_an_answer_the_day_before_had_is_not_shown_as_todays(
    next_morning: NextMorning,
):
    """
    The morning collected it.
    """
    put_off = next_morning.garden.place.read_day().today[0]
    next_morning.press_later(task=put_off, made_ago=-timedelta(hours=1))

    next_morning.run()

    assert next_morning.desk().standing_answers == ()


def test_a_morning_keeps_every_answer_stored(next_morning: NextMorning):
    """
    They are all there is to take one back with.
    """
    put_off = next_morning.garden.place.read_day().today[0]
    next_morning.press_later(task=put_off, made_ago=-timedelta(hours=1))
    folder = next_morning.garden.place.documents_folder / PageCollection.FEEDBACK
    before = {file.name: file.read_bytes() for file in folder.iterdir()}

    next_morning.run()

    assert before
    assert {file.name: file.read_bytes() for file in folder.iterdir()} == before


# %% every answer at every moment


@dataclass(frozen=True, kw_only=True)
class StepWatcher(ProgressReader):
    """
    Does something once, as a morning begins a step.
    """

    step: MorningStep
    """
    The step.
    """

    act: Callable[[], None]
    """
    What is done.
    """

    steps_seen: list[StepProgress] = field(default_factory=list)
    """
    Each state of that step so far.
    """

    def show(self, *, progress: BuildProgress) -> None:
        running = progress.running_step
        if running is None or running.description != self.step:
            return
        self.steps_seen.append(running)
        if len(self.steps_seen) == 1:
            self.act()


@dataclass(frozen=True, kw_only=True)
class AnsweredMorning:
    """
    A later morning during which somebody presses a button of the first day.
    """

    garden: GardenMorning
    """
    The gardener's world after the first morning, one item of whose plan nobody judged.
    """

    label: str
    """
    What the button reads.
    """

    is_undo: bool
    """
    Whether its answer was given before the morning, and Undo is pressed instead.
    """

    made_at: datetime
    """
    When the morning runs.
    """

    @classmethod
    def in_folder(
        cls, *, folder: Path, label: str, is_undo: bool, made_at: datetime
    ) -> AnsweredMorning:
        """
        :param folder: An empty folder.
        :param label: :attr:`label`.
        :param is_undo: :attr:`is_undo`.
        :param made_at: :attr:`made_at`.
        :return: The later morning, before it runs.
        """
        garden = GardenMorning(folder=folder)
        garden.place.private_folder.mkdir(parents=True)
        garden.judge_items(left_out=["plum-tree"], others=[PICKING.work])
        OutsideWorks(items=(PICKING,)).write_to(folder=garden.place.private_folder)
        garden.publish()
        garden.morning.run()
        answered = cls(garden=garden, label=label, is_undo=is_undo, made_at=made_at)
        if is_undo:
            answered._take(at=made_at - timedelta(minutes=30), undone=False)
            assert RefreshedDayChooser(place=garden.place).choose()
        return answered

    def press(self, *, at: datetime) -> None:
        """
        :param at: When the button, or Undo, is pressed.
        """
        self._take(at=at, undone=self.is_undo)

    def _take(self, *, at: datetime, undone: bool) -> None:
        """
        :param at: The moment.
        :param undone: Whether the answer is taken back.
        """
        posted = PostedAnswer(
            answer=self.answer.identifier, sentence="It grows.", undone=undone
        )
        desk = AnswerDesk(place=self.garden.place, clock=lambda: at)
        assert desk.take(posted=posted) is not None

    @cached_property
    def answer(self) -> AnyOfferedAnswer:
        """
        What the button of the first task of the first day that has it stands for.
        """
        return next(
            answer
            for task in self.garden.place.read_day().today
            for answer in task.answers
            if answer.label == self.label
        )

    def run(self, *, watchers: tuple[ProgressReader, ...] = ()) -> None:
        """
        :param watchers: Who is told how far it is.
        """
        replace(
            self.garden.morning,
            made_at=self.made_at,
            progress=ProgressTeller(readers=watchers),
        ).run()

    @property
    def shown(self) -> set[tuple[str, bool]]:
        """
        Each task shown, with whether it asks if the work is still wanted.
        """
        return {
            (task.full_title, isinstance(task.action, QuestionToAnswer))
            for task in self.garden.place.read_day().tasks
        }


@pytest.mark.parametrize("later", [timedelta(hours=5), timedelta(days=1)], ids=str)
@pytest.mark.parametrize("is_undo", [False, True], ids=["fresh", "undo"])
@pytest.mark.parametrize(
    "label", [QuietLabel.LATER, QuietLabel.DONE, ActionLabel.KEEP, ActionLabel.DROP]
)
def test_an_answer_counts_whenever_it_is_given(
    garden: GardenMorning, label: str, is_undo: bool, later: timedelta
):
    """
    Before a later morning of the same day or the next, as each of its steps begins, and
    after it.
    """
    made_at = MADE_AT + later
    mornings = {
        moment: AnsweredMorning.in_folder(
            folder=garden.folder / str(number),
            label=label,
            is_undo=is_undo,
            made_at=made_at,
        )
        for number, moment in enumerate(("before", *MorningStep, "after"))
    }
    for moment, morning in mornings.items():
        if moment == "before":
            morning.press(at=made_at - timedelta(minutes=1))
            morning.run()
            continue
        press = partial(morning.press, at=made_at + timedelta(minutes=1))
        if moment == "after":
            morning.run()
            press()
            assert RefreshedDayChooser(place=morning.garden.place).choose()
            continue
        morning.run(watchers=(StepWatcher(step=moment, act=press),))

    expected = mornings["before"].shown
    assert {
        moment: morning.shown
        for moment, morning in mornings.items()
        if morning.shown != expected
    } == {}


# %% two runs at once


@dataclass(frozen=True, kw_only=True)
class KeptState:
    """
    What a folder holds of the last run.
    """

    shown_day: date
    """
    The date of the day shown.
    """

    listed_day: date
    """
    The date its list is for.
    """

    moment: datetime
    """
    When the run began whose files an answer is brought into.
    """

    @classmethod
    def of_place(cls, *, place: PrivateDayFolder) -> KeptState:
        """
        :param place: The folder.
        :return: What it holds.
        """
        return cls(
            shown_day=place.read_day().day,
            listed_day=DailyList.read_from(file=place.list_file).day,
            moment=RefreshedDay.of_place(place=place).moment.made_at,
        )

    @classmethod
    def left_by(cls, *, moment: datetime) -> KeptState:
        """
        :param moment: When a run began.
        :return: What it is to leave.
        """
        return cls(shown_day=moment.date(), listed_day=moment.date(), moment=moment)


@pytest.mark.parametrize(
    "step", [step for step in MorningStep if step is not MorningStep.MAKE_PAGE]
)
def test_an_older_run_leaves_what_a_newer_one_kept_meanwhile(
    published_garden: GardenMorning, step: MorningStep
):
    """
    Whichever step the older one is at; its own site shows the newer day.

    Nobody else keeps a day while one makes its page.
    """
    tomorrow = MADE_AT + timedelta(days=1)
    newer = replace(
        published_garden.morning,
        made_at=tomorrow,
        site_directory=published_garden.folder / "newer",
    )
    older = replace(
        published_garden.morning,
        progress=ProgressTeller(readers=(StepWatcher(step=step, act=newer.run),)),
    )

    files = older.run()

    place = published_garden.place
    assert KeptState.of_place(place=place) == KeptState.left_by(moment=tomorrow)
    assert files.private_day.day == tomorrow.date()


def test_a_run_waits_to_write_until_nobody_else_does(published_garden: GardenMorning):
    """
    Nothing of the day is written while somebody changes the folder.
    """
    published_garden.morning.run()
    place = published_garden.place
    made_at = MADE_AT + timedelta(days=1)
    is_choosing = threading.Event()
    later = replace(
        published_garden.morning,
        made_at=made_at,
        progress=ProgressTeller(
            readers=(StepWatcher(step=MorningStep.CHOOSE_LIST, act=is_choosing.set),)
        ),
    )

    with ThreadPoolExecutor() as pool:
        with place.changing():
            run = pool.submit(later.run)
            assert is_choosing.wait(timeout=60)
            _, unfinished = wait([run], timeout=2)
            while_held = KeptState.of_place(place=place)
        run.result()

    assert unfinished == {run}
    assert while_held == KeptState.left_by(moment=MADE_AT)
    assert KeptState.of_place(place=place) == KeptState.left_by(moment=made_at)
