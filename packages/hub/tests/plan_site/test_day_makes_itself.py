"""
Tests for the local site making the owner's day once a day without being asked.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

from basstler.github.repository import Repository
from basstler.plan_site.build_progress import (
    BuildProgress,
    LatestProgress,
    StepProgress,
)
from basstler.plan_site.hub import RegistryFileReading
from basstler.plan_site.local_repositories import RepositorySelection
from basstler.plan_site.local_server import LocalSiteServer
from basstler.plan_site.local_site import (
    LocalBuildAttribute,
    LocalSite,
    NoConnectionFailure,
    SiteBuild,
)
from basstler.plan_site.locations import PrivateFolderLocation
from basstler.plan_site.morning import MorningStep
from basstler.plan_site.private_day.answer_desk import AnswerDesk
from basstler.plan_site.private_day.owner_day_request import OwnerDayRequest
from basstler.plan_site.private_day.private_day import PrivateDay
from basstler.plan_site.private_day.private_place import PrivateDayFolder
from basstler.plan_site.private_day.task_actions import QuietLabel
from basstler.recommender.locations import (
    PrivateInputFile,
    RecommenderProjectLocation,
)
from basstler.recommender.page_documents import FeedbackDocument
from basstler.shell_configuration import PersonalNotesSetting
from basstler.text_file import TextFile
from basstler_testing.constants.paths import PriorityPolicyFile

from .private_day_making import PrivateMorning
from .test_answering_on_the_local_site import DayBuild, card_of, path_of
from .test_local_server import answering, request
from .test_local_site import HeldRebuilds, SettableClock
from .test_private_hub import PHONE_WIDTH
from .work_observation.dated_repository import DatedRepository

TOKYO = "Asia/Tokyo"
"""
Where the owner's days begin nine hours before those of the clock.
"""

LATE_EVENING = datetime(2030, 1, 21, 23, tzinfo=UTC)
"""
When it is already the morning of the next day in :data:`TOKYO`.
"""

# %% a day to make


@dataclass(kw_only=True)
class MorningBuild(DayBuild):
    """
    Makes the day :attr:`clock` tells, or fails with :attr:`failure`, and shows it.
    """

    day: PrivateDay
    """
    The day on any date.
    """

    clock: SettableClock
    """
    Tells the time.
    """

    failure: str | None = None
    """
    Why it fails, ``None`` when it succeeds.
    """

    runs: int = 0
    """
    How many times it ran.
    """

    def build(self, *, output: Path) -> str | None:
        self.runs += 1
        if self.failure is not None:
            return self.failure
        today = self.clock.now.date()
        self.place.write_day(day=replace(self.day, day=today))
        return super().build(output=output)


@dataclass(kw_only=True)
class OwnerSite:
    """
    An owner's local site whose builds wait for the test.
    """

    site: LocalSite
    """
    The site.
    """

    morning: MorningBuild
    """
    What makes their day.
    """

    rebuilds: HeldRebuilds
    """
    The builds that wait.
    """

    clock: SettableClock
    """
    Tells the time.
    """

    place: PrivateDayFolder
    """
    Their private folder.
    """

    @property
    def kept_day(self) -> date | None:
        """
        The day the folder holds.
        """
        kept = self.place.read_day()
        return None if kept is None else kept.day

    def start(self) -> None:
        """
        Start serving and let every build run.
        """
        self.site.start()
        self.rebuilds.run()

    def open_page(self) -> None:
        """
        View a page and let what it started run.
        """
        self.site.refresh_if_stale()
        self.rebuilds.run()


@pytest.fixture
def day(tmp_path: Path) -> PrivateDay:
    """
    An invented person's day.
    """
    return PrivateMorning.in_folder(folder=tmp_path).day_with_answers


@pytest.fixture
def owner(tmp_path: Path, day: PrivateDay) -> OwnerSite:
    """
    Their site on the day after the one their folder holds, built once before.
    """
    clock = SettableClock(
        now=datetime.combine(day.day + timedelta(days=1), datetime.min.time(), UTC)
    )
    place = PrivateDayFolder(private_folder=tmp_path / "private")
    place.write_day(day=day)
    policy = place.private_folder / PrivateFolderLocation.PRIORITY_POLICY
    TextFile(path=policy).write(
        text=PriorityPolicyFile.MORNING.value.read_bytes().decode()
    )
    set_time_zone(place, "UTC")
    morning = MorningBuild(place=place, day=day, clock=clock)
    rebuilds = HeldRebuilds()
    site = LocalSite(
        site_build=DayBuild(place=place),
        requested_build=morning,
        daily_request=OwnerDayRequest(place=place, selection=RepositorySelection()),
        directory=tmp_path / "builds",
        clock=clock,
        start_rebuild=rebuilds,
    )
    site.refresh()
    return OwnerSite(
        site=site, morning=morning, rebuilds=rebuilds, clock=clock, place=place
    )


def set_time_zone(place: PrivateDayFolder, name: str) -> None:
    """
    :param place: The owner's private folder.
    :param name: Where their days begin from now on.
    """
    TextFile(path=place.private_folder / PrivateInputFile.MORNING).write(
        text=json.dumps({"time_zone": name})
    )


# %% once a day


def test_the_day_of_yesterday_is_made_anew_at_the_start(owner: OwnerSite):
    """
    By the same build as Refresh runs.
    """
    owner.start()

    assert owner.kept_day == owner.clock.now.date()
    assert owner.morning.runs == 1


def test_no_day_is_made_where_todays_is_kept(owner: OwnerSite, day: PrivateDay):
    """
    A start then only builds the site.
    """
    owner.place.write_day(day=replace(day, day=owner.clock.now.date()))

    owner.start()

    assert owner.morning.runs == 0


def test_the_first_day_is_made_at_the_start(owner: OwnerSite):
    """
    Where the folder holds none.
    """
    (owner.place.private_folder / PrivateFolderLocation.DAY).unlink()

    owner.start()

    assert owner.kept_day == owner.clock.now.date()


def test_a_page_opened_after_midnight_makes_the_new_day(owner: OwnerSite):
    """
    Where the server was left running, however fresh the site is.
    """
    owner.start()
    owner.clock.now += timedelta(days=1) - owner.site.stale_after
    owner.open_page()
    before_midnight = owner.morning.runs
    owner.clock.now += owner.site.stale_after
    owner.open_page()

    assert (before_midnight, owner.morning.runs) == (1, 2)
    assert owner.kept_day == owner.clock.now.date()


def test_the_day_changes_where_the_owner_is(owner: OwnerSite, day: PrivateDay):
    """
    Not where the clock is.
    """
    owner.clock.now = LATE_EVENING
    owner.place.write_day(day=replace(day, day=LATE_EVENING.date()))
    daily = owner.site.daily_request
    due_by_time_zone = {}

    for name in ("UTC", TOKYO):
        set_time_zone(owner.place, name)
        due_by_time_zone[name] = daily.is_due(now=LATE_EVENING)

    assert due_by_time_zone == {"UTC": False, TOKYO: True}


def test_a_day_that_failed_is_not_tried_again_by_itself(owner: OwnerSite):
    """
    Until the next day; Refresh and another start of the server try again.
    """
    owner.morning.failure = f"{MorningStep.RANK_WORK} failed:\nno answer"
    owner.start()
    for _ in range(3):
        owner.clock.now += owner.site.stale_after + timedelta(seconds=1)
        owner.open_page()
    by_itself = owner.morning.runs
    owner.site.refresh_on_request()
    owner.rebuilds.run()
    after_refresh = owner.morning.runs
    owner.clock.now += timedelta(days=1)
    owner.open_page()

    assert (by_itself, after_refresh, owner.morning.runs) == (1, 2, 3)
    assert owner.site.refresh_failure == owner.morning.failure


def test_a_refresh_that_fails_after_midnight_is_the_only_try(owner: OwnerSite):
    """
    The page it sends the browser back to starts no other.
    """
    owner.start()
    owner.clock.now += timedelta(days=1)
    owner.morning.failure = "no answer"
    owner.site.refresh_on_request()
    owner.rebuilds.run()
    owner.open_page()

    assert owner.morning.runs == 2


def test_broken_settings_are_left_to_the_day_to_name(owner: OwnerSite):
    """
    Every page still opens.
    """
    TextFile(path=owner.place.private_folder / PrivateInputFile.MORNING).write(text="{")

    owner.start()

    assert owner.morning.runs == 1


@pytest.mark.parametrize("registry", [None, Repository(owner="owner", name="registry")])
def test_without_a_policy_only_the_site_is_built(
    owner: OwnerSite, tmp_path: Path, registry: Repository | None
):
    """
    Nobody asked for a day; a registry that holds none is asked once a day.
    """
    (owner.place.private_folder / PrivateFolderLocation.PRIORITY_POLICY).unlink()
    asked = []

    @dataclass(frozen=True, kw_only=True)
    class NoPolicySelection(RepositorySelection):
        """
        A registry without a policy.
        """

        def read_policy_file(self) -> RegistryFileReading:
            """
            Note that it was asked.
            """
            asked.append(self.registry)
            return RegistryFileReading()

    owner.site.daily_request.selection = NoPolicySelection(registry=registry)
    owner.start()
    owner.open_page()

    assert owner.morning.runs == 0
    assert asked == ([] if registry is None else [registry])


@pytest.fixture
def policy_registry(owner: OwnerSite, tmp_path: Path) -> DatedRepository:
    """
    A registry that holds the policy in place of the owner's folder.
    """
    own = owner.place.private_folder / PrivateFolderLocation.PRIORITY_POLICY
    remotes = tmp_path / "remotes"
    notes = DatedRepository.create_under(
        remote_root=remotes, repository=Repository(owner="owner", name="registry")
    )
    notes.commit(subject="Begin", day=owner.clock.now.date())
    notes.start_branch(branch_name=PersonalNotesSetting.BRANCH.default)
    notes.commit(
        subject="Keep the policy",
        day=owner.clock.now.date(),
        files={
            RecommenderProjectLocation.PRIORITY_POLICY.value: TextFile(path=own).read()
        },
    )
    own.unlink()
    owner.site.daily_request.selection = RepositorySelection(
        registry=notes.repository, remote_root=remotes.as_posix()
    )
    return notes


def test_a_registry_out_of_reach_is_named_and_asked_again_later(
    owner: OwnerSite, policy_registry: DatedRepository, tmp_path: Path
):
    """
    When a page is opened a few minutes after, not at every page.
    """
    away = tmp_path / "away"
    (tmp_path / "remotes").rename(away)
    owner.start()
    failure = owner.site.refresh_failure
    runs_while_away = owner.morning.runs
    away.rename(tmp_path / "remotes")
    owner.clock.now += timedelta(minutes=1)
    owner.open_page()
    runs_at_once = owner.morning.runs
    owner.clock.now += owner.site.daily_request.retry_after
    owner.open_page()

    assert str(policy_registry.repository) in failure
    assert (runs_while_away, runs_at_once, owner.morning.runs) == (0, 0, 1)
    assert owner.site.refresh_failure is None


def test_a_day_that_found_no_connection_is_asked_for_again_a_little_later(
    owner: OwnerSite,
):
    """
    When a page is opened, at most every few minutes, though the owner's policy is at
    hand.
    """
    owner.morning.failure = NoConnectionFailure("no answer from GitHub")
    owner.start()
    runs = [owner.morning.runs]
    retry_after = owner.site.daily_request.retry_after
    for wait in (timedelta(minutes=1), retry_after, timedelta(minutes=1)):
        owner.clock.now += wait
        owner.open_page()
        runs.append(owner.morning.runs)
    owner.morning.failure = None
    owner.clock.now += retry_after
    owner.open_page()

    assert runs == [1, 1, 2, 2]
    assert owner.kept_day == owner.clock.now.date()
    assert owner.site.refresh_failure is None


def test_the_first_site_is_shown_before_the_day_is_made(owner: OwnerSite):
    """
    So that the old day can be read meanwhile.
    """
    owner.site.current = None
    owner.site.refresh_in_background()
    [first] = owner.rebuilds.held
    owner.rebuilds.held.clear()
    first()

    assert owner.site.current is not None
    assert (owner.morning.runs, owner.site.rebuilding) == (0, True)
    owner.rebuilds.run()
    assert (owner.morning.runs, owner.site.rebuilding) == (1, False)


# %% in the browser


@dataclass(kw_only=True)
class HeldMorning(SiteBuild):
    """
    Makes the day once the test lets it, so that the old one can be used meanwhile.
    """

    morning: MorningBuild
    """
    What makes it.
    """

    began: threading.Event = field(default_factory=threading.Event)
    """
    Set once it began.
    """

    released: threading.Event = field(default_factory=threading.Event)
    """
    Set by the test to let it end.
    """

    def build(self, *, output: Path) -> str | None:
        self.began.set()
        self.released.wait(timeout=20)
        return self.morning.build(output=output)


@pytest.fixture
def held_morning(owner: OwnerSite) -> Iterator[HeldMorning]:
    """
    What makes the day of :func:`owner`, in a thread of its own.
    """
    held = HeldMorning(morning=owner.morning)
    owner.site.requested_build = held
    owner.site.start_rebuild = lambda rebuild: LocalSite.start_in_a_thread(
        rebuild=rebuild
    )
    yield held
    held.released.set()
    owner.site.idle.wait(timeout=20)


@pytest.fixture
def server(owner: OwnerSite) -> Iterator[LocalSiteServer]:
    """
    The served site, whose running build has fetched three of twelve repositories.
    """
    server = LocalSiteServer(
        site=owner.site,
        port=0,
        answer_desk=AnswerDesk(place=owner.place),
        rebuild_poll_interval=timedelta(milliseconds=50),
        latest_progress=LatestProgress(
            progress=BuildProgress(
                steps=(
                    StepProgress(description=MorningStep.COLLECT_ANSWERS, seconds=0.4),
                    StepProgress(
                        description="Fetching the repositories' plans",
                        done_count=3,
                        total_count=12,
                    ),
                )
            )
        ),
    )
    with answering(server):
        yield server


@pytest.fixture
def phone_page(server: LocalSiteServer, browser_page: Page) -> Page:
    """
    The hub page on a phone.
    """
    browser_page.set_viewport_size({"width": PHONE_WIDTH, "height": 844})
    browser_page.route(f"{server.url}**", lambda route: route.continue_())
    return browser_page


def test_the_old_day_can_be_used_until_the_new_one_takes_its_place(
    owner: OwnerSite,
    held_morning: HeldMorning,
    server: LocalSiteServer,
    phone_page: Page,
    day: PrivateDay,
):
    """
    One line says what is made and how far it is; an answer given meanwhile is kept.
    """
    phone_page.goto(server.url)
    line = phone_page.locator(f"[{LocalBuildAttribute.PROGRESS}]")
    expect(line).to_contain_text("Making today's list")
    expect(line).to_contain_text("3 of 12")
    expect(line.get_by_text(MorningStep.COLLECT_ANSWERS)).to_be_hidden()
    task = day.today[0]

    card_of(phone_page, task).get_by_role("button", name=QuietLabel.LATER).click()
    expect(card_of(phone_page, task)).to_be_hidden()
    held_morning.released.set()

    expect(line).not_to_contain_text("Making today's list")
    assert owner.kept_day == owner.clock.now.date()
    answer = owner.place.read_answer(
        path=path_of(task, QuietLabel.LATER), kind=FeedbackDocument
    )
    assert not answer.undone
    expect(card_of(phone_page, task)).to_be_hidden()
    assert phone_page.evaluate("document.body.scrollWidth") <= PHONE_WIDTH


def test_two_pages_opened_at_once_make_one_day(
    owner: OwnerSite, held_morning: HeldMorning, server: LocalSiteServer
):
    """
    The second finds the first one's under way.
    """
    views = [
        threading.Thread(target=request, args=(server,), daemon=True) for _ in range(2)
    ]
    for view in views:
        view.start()
    for view in views:
        view.join(timeout=20)
    held_morning.released.set()
    owner.site.idle.wait(timeout=20)

    assert owner.morning.runs == 1


@pytest.mark.parametrize(
    ("days_later", "heading"),
    [(1, "Yesterday's list, 21 January"), (2, "List of 21 January")],
)
def test_while_the_day_is_made_one_line_says_so_over_the_old_list(
    owner: OwnerSite,
    held_morning: HeldMorning,
    server: LocalSiteServer,
    phone_page: Page,
    day: PrivateDay,
    days_later: int,
    heading: str,
):
    """
    Which is no longer called today's.
    """
    later = datetime.combine(day.day + timedelta(days=days_later), time(hour=9))
    phone_page.clock.set_fixed_time(later)
    owner.clock.now = later.replace(tzinfo=UTC)

    phone_page.goto(server.url)

    expect(phone_page.get_by_text("Making today's list")).to_be_visible()
    expect(phone_page.get_by_role("heading", name=heading)).to_be_visible()
    expect(phone_page.get_by_text("This list is from")).to_be_hidden()
    expect(
        phone_page.locator(f"[{LocalBuildAttribute.REBUILDING_NOTE}]")
    ).to_be_hidden()


def check_failure_is_shown(page: Page, *, day: PrivateDay, reason: str) -> None:
    """
    :param page: A page whose day could not be made.
    :param day: The day it shows.
    :param reason: Why, which is shown once it is asked for.
    """
    alert = page.locator(f"[{LocalBuildAttribute.REFRESH_FAILURE}]")
    expect(
        alert.get_by_text(
            f"Could not make today's list. You see the one from {day.day_text}.",
            exact=True,
        )
    ).to_be_visible()
    expect(page.get_by_text("This list is from")).to_be_hidden()
    expect(page.get_by_role("button", name="Refresh")).to_be_visible()
    expect(alert.get_by_text(reason)).to_be_hidden()
    alert.locator("summary").click()
    expect(alert.get_by_text(reason)).to_be_visible()


def test_the_page_says_in_one_line_that_no_day_was_made(
    owner: OwnerSite, server: LocalSiteServer, phone_page: Page, day: PrivateDay
):
    """
    Why is there for who asks for it.
    """
    owner.morning.failure = "no answer from GitHub"
    owner.start()

    phone_page.goto(server.url)

    check_failure_is_shown(phone_page, day=day, reason=owner.morning.failure)


def test_a_page_open_while_the_day_fails_says_so_by_itself(
    owner: OwnerSite,
    held_morning: HeldMorning,
    server: LocalSiteServer,
    phone_page: Page,
    day: PrivateDay,
):
    """
    With the same words.
    """
    owner.morning.failure = "no answer from GitHub"
    phone_page.goto(server.url)

    held_morning.released.set()

    check_failure_is_shown(phone_page, day=day, reason=owner.morning.failure)


@dataclass(frozen=True, kw_only=True)
class FailingBuild(SiteBuild):
    """
    Never makes a site.
    """

    failure: str
    """
    Why.
    """

    def build(self, *, output: Path) -> str | None:
        return self.failure


def test_a_first_start_without_a_connection_says_so_in_one_sentence(
    owner: OwnerSite, server: LocalSiteServer, phone_page: Page
):
    """
    Where no earlier site is there to show; what the build printed is behind Why.
    """
    owner.site.current = owner.site.built_at = None
    owner.site.site_build = FailingBuild(
        failure=NoConnectionFailure("Traceback: no answer from GitHub")
    )
    owner.site.refresh()

    phone_page.goto(server.url)

    alert = phone_page.get_by_role("alert")
    expect(
        alert.get_by_text(
            "Could not make today's list: GitHub could not be reached. It is tried "
            "again when you open this page.",
            exact=True,
        )
    ).to_be_visible()
    printed = alert.get_by_text(owner.site.failure)
    expect(printed).to_be_hidden()
    alert.locator("summary").click()
    expect(printed).to_be_visible()


@pytest.mark.parametrize(
    ("failure", "sentence"),
    [
        ("a broken file", "Could not refresh."),
        (
            NoConnectionFailure("no answer from GitHub"),
            "Could not refresh: GitHub could not be reached.",
        ),
    ],
    ids=["broken", "no connection"],
)
def test_a_refresh_that_fails_on_a_day_with_a_list_says_from_when_the_list_is(
    owner: OwnerSite,
    server: LocalSiteServer,
    phone_page: Page,
    failure: str,
    sentence: str,
):
    """
    Which is today's already.
    """
    owner.start()
    owner.morning.failure = failure
    owner.site.refresh_on_request()
    owner.rebuilds.run()

    phone_page.goto(server.url)

    made_at = owner.place.read_day().ranked_at.astimezone()
    alert = phone_page.locator(f"[{LocalBuildAttribute.REFRESH_FAILURE}]")
    expect(
        alert.get_by_text(
            f"{sentence} You see the list of {made_at:%H:%M}.", exact=True
        )
    ).to_be_visible()


@pytest.mark.parametrize("has_site", [False, True])
def test_any_failure_of_the_owners_site_is_one_line_with_its_cause_behind_why(
    owner: OwnerSite, server: LocalSiteServer, phone_page: Page, has_site: bool
):
    """
    Also of a build that makes no day, with an earlier site or without one.
    """
    if not has_site:
        owner.site.current = owner.site.built_at = None
    owner.site.site_build = FailingBuild(failure="Traceback: a broken file")
    owner.site.refresh()

    phone_page.goto(server.url)

    alert = phone_page.get_by_role("alert")
    told = (
        "Could not build the site anew." if has_site else "Could not make today's list."
    )
    expect(alert.get_by_text(told, exact=True)).to_be_visible()
    printed = alert.get_by_text(owner.site.failure)
    expect(printed).to_be_hidden()
    alert.locator("summary").click()
    expect(printed).to_be_visible()


def test_a_day_and_a_site_that_both_fail_are_one_alert(
    owner: OwnerSite, server: LocalSiteServer, phone_page: Page, day: PrivateDay
):
    """
    Each says why behind the same Why.
    """
    owner.morning.failure = NoConnectionFailure("no answer from GitHub")
    owner.start()
    owner.site.site_build = FailingBuild(
        failure=NoConnectionFailure("no answer from the registry")
    )
    owner.site.refresh()

    phone_page.goto(server.url)

    alert = phone_page.locator("form").get_by_role("alert")
    expect(alert).to_have_count(1)
    alert.locator("summary").click()
    for failure in (owner.site.refresh_failure, owner.site.failure):
        expect(alert.get_by_text(failure)).to_be_visible()
