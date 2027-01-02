"""
Tests for the ranking of what to work on next as the site build publishes it: the file
the hub reads and the hub's panel showing it, on the public and the local site, and the
panel in the browser.
"""

from __future__ import annotations

import socket
import dataclasses
import html
import json
import mimetypes
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from functools import partial
from http import HTTPMethod, HTTPStatus
from http.server import (
    BaseHTTPRequestHandler,
    SimpleHTTPRequestHandler,
    ThreadingHTTPServer,
)
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pydantic
import pytest
import yaml
from playwright.sync_api import Locator, Page, Route, expect

from basstler.github.account import GitHubAccount
from basstler.github.client import RetryPolicy
from basstler.github.credential import GitHubCommand
from basstler.github.exceptions import GitHubUnreachableError
from basstler.github.issue import AuthoredIssue
from basstler.github.pull_request_description import (
    PullRequestDescription,
    UpstreamPullRequestLink,
)
from basstler.github.pull_request_record import PullRequestField
from basstler.github.pull_request_state import ForkLineage, PullRequestRecord
from basstler.github.release_version import InstalledBuild
from basstler.github.repository import PullRequestReference, Repository
from basstler.github.repository_visibility import RepositoryVisibility
from basstler.github.states import CombinedCheckState, RestPullRequestState
from basstler.locations import ProjectLocation
from basstler.package_map import Distribution
from basstler.plan.dependencies import ItemReference
from basstler.plan.model import (
    HandoverRecord,
    ItemStatus,
    ManifestKey,
    PlanDocument,
)
from basstler.plan.structure import Plan
from basstler.plan.work_classification import WorkKind
from basstler.plan_site.__main__ import HubSite, PlanSource, SiteDigest, SiteFile
from basstler.plan_site.site_repository import PlanSiteCommand
from basstler.plan_site.cards import ResolveAction, ResolveLabel
from basstler.plan_site.exceptions import (
    RankingFileUnreadable,
    RankingOutdated,
    RankingUnreadable,
    RegistryUnreadableError,
)
from basstler.plan_site.hub import PlanHub, SiteAddress
from basstler.plan_site.hub_page import HubPage, SiteSummary
from basstler.plan_site.local_build import LocalSiteBuild
from basstler.plan_site.local_commands import LocalSiteCommand
from basstler.plan_site.local_repositories import RepositorySelection
from basstler.plan_site.local_server import BuiltPage
from basstler.plan_site.local_site import LocalBuildAttribute
from basstler.plan_site.locations import SiteProjectLocation, SiteTemplate
from basstler.plan_site.phone_widget import PhoneWidgetComposer
from basstler.plan_site.published_site import SiteFileClient
from basstler.plan_site.publication_scope import (
    EveryRepository,
    PublicRepositoriesOnly,
)
from basstler.plan_site.refilled_day import RefilledDay
from basstler.plan_site.recommendations import (
    DayQueue,
    HubTab,
    RankingAddressParameter,
    RankingPanel,
    RankingPanelAttribute,
    Recommendations,
    RecommendedTask,
)
from basstler.plan_site.published_ranking import PublishedRanking
from basstler.plan_site.recommender_command import (
    DayListOptions,
    RecommenderExitCode,
    print_next_tasks,
    recommender_app,
)
from basstler.recommender.day_list import (
    DayFinding,
    DayList,
    DayTask,
    EmptyQueue,
    TaskReason,
)
from basstler.recommender.day_refill import DayFillingRules, StackedWork
from basstler.recommender.locations import RecommenderProjectLocation
from basstler.recommender.priority_policy import (
    DailyQueue,
    DefaultPriorityPolicy,
    FocusArea,
    PriorityPolicy,
    TaskSourceSlotsOfTheDay,
    WeeklyTarget,
)
from basstler.recommender.ranking_finding import RankingFinding
from basstler.recommender.ranking_origin import (
    RankedRepository,
    RankingOrigin,
    UnreadWork,
)
from basstler.recommender.work_ranker import WorkRanker
from basstler.recommender.work_task import (
    IssueTask,
    PullRequestStageTask,
    WaitingReason,
    WaitingWork,
)
from basstler.render_common import TemplatePage
from basstler.text_file import TextFile

from basstler_testing.constants.paths import (
    DatasetLocation,
    PriorityPolicyFile,
    RecordedRankedWorkAnswer,
)
from basstler_testing.constants.site import SitePlan, SiteRepository, SiteSampleText
from basstler_testing.fixture_plans import PLAN_UNDER_TEST_ID
from basstler_testing.github.pull_request_api import api_pull_request
from basstler_testing.github.visibility_client import visibility_client
from basstler_testing.manifest_builders import manifest_item, minimal_plan
from basstler_testing.plan.first_plan import (
    FIRST_PLAN,
    OPEN_PULL_REQUEST,
    PLAN_REPOSITORY,
)
from basstler_testing.plan.other_repository_notes import item_in_other_repository
from basstler_testing.plan_site.notes_remote import publish_notes
from basstler_testing.recorded_pull_requests import RecordedPullRequestSource

from .browser_script import BrowserScript
from .plan_page_builders import SampleSiteAssets

NOTES_REPOSITORY = SiteRepository.NOTES.value
"""
The repository whose notes hold the dataset's plans, the hub file and the policy.
"""

POLICY_TEXT = TextFile(path=PriorityPolicyFile.RANKING.value).read()
"""
A policy giving daily slots to every task source the ranking has.
"""

RANKING_FILE_URL = f"{SiteSampleText.SITE_URL}{SiteFile.RECOMMENDATIONS.as_posix()}"
"""
Where the site under test serves the ranking's file.
"""

OPEN_ITEM = FIRST_PLAN.items[1]
"""
The first plan's item whose pull request is an open draft, which the second plan's one
item waits on.
"""

UNASSIGNED_ISSUE, ASSIGNED_ISSUE = (
    AuthoredIssue.from_json(data=issue)
    for issue in json.loads(
        TextFile(path=RecordedRankedWorkAnswer.OPEN_ISSUES.value).read()
    )[:2]
)
"""
The dataset's first two issues someone else opened: one assigned to nobody, one assigned
to another account.
"""

[PRIVATE_ITEM_TITLE] = [
    item.title
    for source in PlanSource.every_plan_in(
        plans_directory=DatasetLocation.SITE_PRIVATE_PLANS.value
    )
    for item in Plan.from_mapping(data=source.manifest).items
]
"""
The title of the private repository's one item, which is ready to start.
"""

# %% the built site


def dataset_plans() -> dict[Path, str]:
    """
    :return: The dataset's plans files, by their path inside the plans directory.
    """
    return {
        path.relative_to(DatasetLocation.SITE_PLANS.value): TextFile(path=path).read()
        for path in DatasetLocation.SITE_PLANS.value.rglob("*")
        if path.is_file()
    }


def publish_registry(
    remote_root: Path,
    plans: dict[Path, str],
    listed: tuple[Repository, ...] = (NOTES_REPOSITORY,),
    site_url: str | None = SiteSampleText.SITE_URL.value,
) -> Path:
    """
    Make the notes repository's notes hold plans, a hub file listing repositories, and
    the policy.

    :param remote_root: An empty directory standing in for GitHub.
    :param plans: The plans files, by their path inside the plans directory.
    :param listed: The repositories the hub file lists.
    :param site_url: The site's address the hub file names, ``None`` for none.
    :return: *remote_root*.
    """
    hub = PlanHub(
        registry=str(NOTES_REPOSITORY),
        repositories=[str(repository) for repository in listed],
        site_url=site_url,
    )
    publish_notes(
        remote_root,
        NOTES_REPOSITORY,
        {
            **plans,
            SiteProjectLocation.PLAN_HUB.relative_to(
                ProjectLocation.PLANS
            ): hub.to_text(),
            RecommenderProjectLocation.PRIORITY_POLICY.relative_to(
                ProjectLocation.PLANS
            ): POLICY_TEXT,
        },
    )
    return remote_root


def hub_site_over(
    remote_root: Path, pull_request_source: RecordedPullRequestSource
) -> HubSite:
    """
    :param remote_root: The directory :func:`publish_registry` filled.
    :param pull_request_source: The live state of the plans' pull requests.
    :return: The site over the registry, ranking by its policy.
    """
    hub = PlanHub.from_registry(registry=NOTES_REPOSITORY, remote_root=str(remote_root))
    return HubSite(
        address=SiteAddress(site_url=hub.site_url),
        pull_request_source=pull_request_source,
        hub=hub,
        publication_scope=EveryRepository(),
        remote_root=str(remote_root),
        priority_policy=HubSite.read_priority_policy(
            registry=NOTES_REPOSITORY, remote_root=str(remote_root)
        ),
        policy_repository=NOTES_REPOSITORY,
    )


def published_recommendations(site_directory: Path) -> Recommendations:
    """
    :param site_directory: The directory a ranking site was built into.
    :return: The ranking it publishes, read back from its file.
    """
    return Recommendations.from_json(
        data=json.loads(TextFile(path=site_directory / SiteFile.RECOMMENDATIONS).read())
    )


@pytest.fixture
def registry_remotes(tmp_path: Path) -> Path:
    """
    A directory standing in for GitHub, where the notes repository's notes hold the
    dataset's plans, a hub file listing that repository, and the policy.
    """
    return publish_registry(tmp_path / "remotes", dataset_plans())


@pytest.fixture
def hub_site(
    registry_remotes: Path, pull_request_source: RecordedPullRequestSource
) -> HubSite:
    """
    The site over the registry, ranking by its policy, where two issues are open on the
    notes repository.
    """
    pull_request_source.issues[NOTES_REPOSITORY] = [UNASSIGNED_ISSUE, ASSIGNED_ISSUE]
    return hub_site_over(registry_remotes, pull_request_source)


@pytest.fixture
def built_site(hub_site: HubSite, tmp_path: Path) -> Path:
    """
    The directory :func:`hub_site` was built into.
    """
    output = tmp_path / "site"
    hub_site.build(output=output)
    return output


@pytest.fixture
def built(hub_site: HubSite, tmp_path: Path) -> SiteSummary:
    """
    The summary of :func:`hub_site` built into a directory of its own.
    """
    return hub_site.build(output=tmp_path / "summarised-site")


@pytest.fixture
def recommendations(built_site: Path) -> Recommendations:
    """
    The ranking the built site publishes, read back from its file.
    """
    return published_recommendations(built_site)


# %% asking for the day's tasks from a shell


def answering(handler: Callable[..., BaseHTTPRequestHandler]) -> Iterator[str]:
    """
    :param handler: What answers each request.
    :return: The address it answers at on this computer, until resumed.
    """
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    with server, ThreadPoolExecutor() as executor:
        executor.submit(server.serve_forever)
        try:
            yield f"http://127.0.0.1:{server.server_port}/"
        finally:
            server.shutdown()


@pytest.fixture
def served_site_url(built_site: Path) -> Iterator[str]:
    """
    The address :func:`built_site` is served from, on this computer.
    """
    yield from answering(partial(SimpleHTTPRequestHandler, directory=built_site))


@pytest.fixture
def moved_site_url(served_site_url: str) -> Iterator[str]:
    """
    An address that redirects every read to :func:`served_site_url`.
    """

    class MovedSite(BaseHTTPRequestHandler):
        """
        Redirects to the file of the same name.
        """

        def do_GET(self) -> None:
            """
            Redirect the read.
            """
            self.send_response(HTTPStatus.FOUND)
            self.send_header("Location", served_site_url + self.path.rpartition("/")[2])
            self.end_headers()

    yield from answering(MovedSite)


def test_the_days_tasks_are_printed_with_how_to_take_each_up(
    served_site_url: str,
    recommendations: Recommendations,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
):
    """
    In the order of the diverse day's queue: a plan item's task with its command, an
    issue with its page.
    """
    remotes = publish_registry(tmp_path / "registry", {}, site_url=served_site_url)

    status = print_next_tasks(NOTES_REPOSITORY, str(remotes))

    printed = capsys.readouterr().out
    day = recommendations.diverse_day
    shown = [
        text
        for task in day.tasks
        for text in (task.title, task.actionable_because, task.command or task.page_url)
    ]
    assert len(day.tasks) == 2
    assert status is RecommenderExitCode.SUCCESS
    assert [text for text in shown if text in printed] == shown
    assert sorted(shown, key=printed.index) == shown


def test_new_work_is_held_back_over_the_awaiting_review_limit(
    recommendations: Recommendations,
):
    """
    As the hub does, which then offers no action for a task starting new work.
    """
    over_the_limit = dataclasses.replace(
        recommendations,
        waiting=waiting_for(WaitingReason.REVIEW),
        awaiting_review_limit=0,
    )
    [new_work] = [task for task in recommendations.tasks if task.starts_new_work][:1]

    assert new_work.page_url in recommendations.text_of(day=recommendations.diverse_day)
    assert new_work.page_url not in over_the_limit.text_of(
        day=over_the_limit.diverse_day
    )


@pytest.mark.parametrize(
    ("ranks_tasks", "sentence"),
    [(False, EmptyQueue.NOTHING_NEEDS_YOU), (True, EmptyQueue.NO_SLOT_FILLED)],
    ids=["nothing ranked", "no task fits the day"],
)
def test_a_day_without_a_task_says_why(
    ranks_tasks: bool, sentence: EmptyQueue, recommendations: Recommendations
):
    """
    In the words of the hub, rather than a count of nothing alone.
    """
    ranking = dataclasses.replace(
        recommendations, tasks=recommendations.tasks if ranks_tasks else ()
    )
    day = dataclasses.replace(ranking.diverse_day, tasks=())

    assert sentence in ranking.text_of(day=day)


def test_what_was_not_read_is_said_before_the_day_s_tasks(
    recommendations: Recommendations,
):
    """
    A day that may lack tasks never looks whole.
    """
    unread = UnreadWork(
        repository=SiteRepository.MISSING.value,
        plan_id=None,
        reason="it could not be fetched",
    )
    ranking = dataclasses.replace(
        recommendations,
        origin=dataclasses.replace(recommendations.origin, unread=(unread,)),
    )
    day = ranking.diverse_day
    assert unread.notice not in recommendations.text_of(day=day)

    printed = ranking.text_of(day=day)

    assert unread.notice in printed.split("\n")
    assert printed.index(unread.notice) < printed.index(day.tasks[0].title)


def test_the_day_is_printed_from_a_ranking_s_own_file(
    built_site: Path,
    recommendations: Recommendations,
    capsys: pytest.CaptureFixture[str],
):
    """
    Without a registry, whose site may not be published yet.
    """
    path = built_site / SiteFile.RECOMMENDATIONS

    recommender_app(
        ["next", "--ranking", path.as_posix()], result_action="return_value"
    )

    assert capsys.readouterr().out.rstrip("\n") == recommendations.text_of(
        day=recommendations.diverse_day
    )


def test_a_file_that_holds_no_ranking_is_refused(tmp_path: Path):
    """
    Naming the file.
    """
    path = tmp_path / "notes.json"
    TextFile(path=path).write(text="{}")

    with pytest.raises(RankingFileUnreadable) as refused:
        print_next_tasks(options=DayListOptions(ranking=path))

    assert refused.value.path == path
    assert refused.value.built_at is None


def test_a_file_an_older_release_wrote_is_refused_with_its_date(
    recommendations: Recommendations, tmp_path: Path
):
    """
    The cause is its age, not its content.
    """
    path = tmp_path / SiteFile.RECOMMENDATIONS.name
    ranking = recommendations.to_json()
    del ranking["origin"]
    TextFile(path=path).write(text=json.dumps(ranking))

    with pytest.raises(RankingFileUnreadable) as refused:
        Recommendations.from_file(path=path)

    assert refused.value.built_at == recommendations.built_at


def test_a_file_a_newer_release_wrote_is_not_called_older(
    recommendations: Recommendations, tmp_path: Path
):
    """
    It says what was read for it, which no older release's ranking does.
    """
    path = tmp_path / SiteFile.RECOMMENDATIONS.name
    ranking = recommendations.to_json() | {"tasks": "written in another way"}
    TextFile(path=path).write(text=json.dumps(ranking))

    with pytest.raises(RankingFileUnreadable) as refused:
        Recommendations.from_file(path=path)

    assert refused.value.built_at is None
    assert "update basstler" in refused.value.suggest_correction()


def test_a_registry_naming_no_site_is_told_of_the_local_one(tmp_path: Path):
    """
    A private repository's ranking is only on a site served on the owner's computer.
    """
    remotes = publish_registry(tmp_path / "registry", {}, site_url=None)

    with pytest.raises(RankingUnreadable) as refused:
        PublishedRanking(registry=NOTES_REPOSITORY).read(remote_root=str(remotes))

    assert LocalSiteCommand.OPEN in refused.value.suggest_correction()


@pytest.mark.parametrize(
    "site_url", [None, "http://127.0.0.1:1/"], ids=["no site", "no answer"]
)
def test_a_registry_whose_site_gives_no_ranking_is_refused(
    site_url: str | None, tmp_path: Path
):
    """
    Instead of printing that nothing is left to do.
    """
    remotes = publish_registry(tmp_path / "registry", {}, site_url=site_url)

    with pytest.raises(RankingUnreadable) as refused:
        PublishedRanking(
            registry=NOTES_REPOSITORY, retry_policy=RetryPolicy(retries=0)
        ).read(remote_root=str(remotes))

    assert refused.value.site_url == site_url
    assert (site_url or str(NOTES_REPOSITORY)) in refused.value.error_message()
    assert "GitHub" not in refused.value.error_message()


@pytest.mark.parametrize(
    "unusable_from",
    [
        lambda ranking: b"<!DOCTYPE html><title>Log in</title>",
        lambda ranking: b"",
        lambda ranking: b"[]",
        lambda ranking: json.dumps({**ranking, "day_queues": []}).encode(),
        lambda ranking: json.dumps({**ranking, "tasks": [{"rank": 1}]}).encode(),
    ],
    ids=["login page", "empty", "no ranking", "no day", "another release's ranking"],
)
def test_an_answer_that_is_no_usable_ranking_is_refused(
    unusable_from: Callable[[dict[str, Any]], bytes],
    served_site_url: str,
    built_site: Path,
    tmp_path: Path,
):
    """
    Naming the site's address, whatever the site answered in the ranking's place.
    """
    remotes = publish_registry(tmp_path / "registry", {}, site_url=served_site_url)
    published = built_site / SiteFile.RECOMMENDATIONS
    published.write_bytes(unusable_from(json.loads(published.read_bytes())))

    with pytest.raises(RankingUnreadable) as refused:
        PublishedRanking(registry=NOTES_REPOSITORY).read(remote_root=str(remotes))

    assert type(refused.value) is RankingUnreadable
    assert served_site_url in refused.value.error_message()


def test_a_ranking_that_does_not_say_what_it_read_is_refused(
    served_site_url: str, built_site: Path, tmp_path: Path
):
    """
    An older release wrote it, and it could lack work without a word.
    """
    remotes = publish_registry(tmp_path / "registry", {}, site_url=served_site_url)
    published = TextFile(path=built_site / SiteFile.RECOMMENDATIONS)
    ranking = json.loads(published.read())
    built_at = Recommendations.from_json(data=ranking).built_at
    assert ranking.pop("origin") is not None
    published.write(text=json.dumps(ranking))

    with pytest.raises(RankingOutdated) as refused:
        PublishedRanking(registry=NOTES_REPOSITORY).read(remote_root=str(remotes))

    assert refused.value.site_url == served_site_url
    assert refused.value.built_at == built_at
    assert f"{built_at:%Y-%m-%d}" in refused.value.error_message()
    assert PlanSiteCommand.BUILD_START in refused.value.suggest_correction()


def test_a_site_that_moved_is_followed_without_the_proxys_credential(
    moved_site_url: str,
    recommendations: Recommendations,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    As a browser follows it; a proxy answers for the address the site had before.
    """
    received = []
    monkeypatch.setattr(
        SimpleHTTPRequestHandler,
        "log_request",
        lambda handler, *_: received.append(handler.headers),
    )
    monkeypatch.setenv("http_proxy", moved_site_url.replace("//", "//user:password@"))
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    remotes = publish_registry(
        tmp_path / "registry", {}, site_url="http://plans.example/"
    )

    ranking = PublishedRanking(registry=NOTES_REPOSITORY).read(remote_root=str(remotes))

    assert ranking == recommendations
    assert [headers["Proxy-Authorization"] for headers in received] == [None]


def test_an_unreadable_registry_says_how_to_log_in(tmp_path: Path):
    """
    A private registry read from a shell needs the user's own login.
    """
    with pytest.raises(RegistryUnreadableError) as refused:
        print_next_tasks(NOTES_REPOSITORY, str(tmp_path))

    assert GitHubCommand.LOG_IN in refused.value.suggest_correction()


def test_a_slot_no_task_source_fills_is_said(recommendations: Recommendations):
    """
    As the hub says it, so a short day is no surprise.
    """
    ranking = dataclasses.replace(recommendations, slots_without_source=("reading",))

    assert ranking.missing_sources_notice in ranking.text_of(day=ranking.diverse_day)
    assert "reading" in ranking.missing_sources_notice


def day_of_one_task(
    ranking: Recommendations, **changes: Any
) -> tuple[Recommendations, DayQueue]:
    """
    :param ranking: A published ranking.
    :param changes: The fields of its first task to change.
    :return: The ranking, and a day holding that task alone.
    """
    task = dataclasses.replace(ranking.tasks[0], **changes)
    return ranking, dataclasses.replace(ranking.diverse_day, tasks=(task,))


def test_a_task_opening_a_pull_request_upstream_is_taken_up_by_its_form(
    recommendations: Recommendations,
):
    """
    As on the hub, which offers the form before the task's command.
    """
    ranking, day = day_of_one_task(
        recommendations,
        command="/resolve-it",
        contribution_url="https://github.com/upstream/project/compare/main...branch",
    )
    [task] = day.tasks

    printed = ranking.text_of(day=day)

    assert str(task.contribution_url) in printed
    assert task.command not in printed


class HostileText(StrEnum):
    """
    What a site's text may hold that would steer a terminal.
    """

    ENDING = "\x1b[31m\r\nsecond line\x07"
    """
    An escape sequence, a line break and a bell.
    """


@pytest.mark.parametrize("field_name", ["title", "actionable_because", "command"])
def test_a_task_s_text_cannot_steer_the_terminal(
    field_name: str, recommendations: Recommendations
):
    """
    Each task keeps its lines, and no character that does not print.
    """
    ranking, clean_day = day_of_one_task(
        recommendations, **{field_name: "plain"}, contribution_url=None
    )
    _, day = day_of_one_task(
        recommendations,
        **{field_name: f"plain{HostileText.ENDING}"},
        contribution_url=None,
    )

    printed = ranking.text_of(day=day).split("\n")

    assert len(printed) == len(ranking.text_of(day=clean_day).split("\n"))
    assert all(line.isprintable() for line in printed)


def test_the_ranking_s_own_texts_cannot_steer_the_terminal(
    recommendations: Recommendations,
):
    """
    Nor can what is said of the ranking as a whole.
    """
    ranking = dataclasses.replace(
        recommendations,
        slots_without_source=(f"reading{HostileText.ENDING}",),
        default_policy_notice=f"the default{HostileText.ENDING}",
    )

    printed = ranking.text_of(day=ranking.diverse_day)

    assert "reading" in printed
    assert all(line.isprintable() for line in printed.split("\n"))


def test_a_refused_site_is_shown_redacted_and_printable(tmp_path: Path):
    """
    Neither the address nor why it gave nothing shows a password or steers the terminal.
    """
    address = "https://user:a-password@plans.example/"
    refused = RankingUnreadable(
        registry=NOTES_REPOSITORY,
        site_url=address,
        failure=GitHubUnreachableError(
            method=HTTPMethod.GET,
            path="recommendations.json",
            reason=f"no answer from {address}{HostileText.ENDING}",
        ),
    )

    message = refused.error_message()

    assert "a-password" not in message
    assert "plans.example" in message
    assert message.isprintable()


def test_a_refused_site_is_not_blamed_on_a_missing_policy():
    """
    A build without a policy ranks by the default one.
    """
    refused = RankingUnreadable(
        registry=NOTES_REPOSITORY, site_url=SiteSampleText.SITE_URL
    )

    assert "priority policy" not in refused.suggest_correction()


@pytest.mark.parametrize(
    ("waiting_pull_requests", "counted"),
    [(1, "1 pull request waits"), (2, "2 pull requests wait")],
)
def test_the_pull_requests_over_the_limit_are_counted(
    waiting_pull_requests: int, counted: str, recommendations: Recommendations
):
    """
    In the singular for one.
    """
    over_limit = dataclasses.replace(
        recommendations,
        waiting=waiting_for(*[WaitingReason.REVIEW] * waiting_pull_requests),
        awaiting_review_limit=0,
    )

    assert counted in over_limit.over_limit_reason
    assert over_limit.over_limit_reason in over_limit.text_of(
        day=over_limit.diverse_day
    )


def test_the_default_policy_is_not_called_the_owner_s(
    recommendations: Recommendations,
):
    """
    The default policy is named, with how to replace it, as on the hub.
    """
    ranking = dataclasses.replace(
        recommendations,
        waiting=waiting_for(WaitingReason.REVIEW),
        awaiting_review_limit=0,
        default_policy_notice="The default ranks; save a policy to replace it.",
    )

    printed = ranking.text_of(day=ranking.diverse_day)

    assert ranking.default_policy_notice in printed
    assert "your policy" not in printed


@pytest.mark.parametrize(
    "site_url",
    [
        "plans.example.com",
        "ftp://plans.example.com/",
        "http://[plans/",
        "http://plans.example.com:port/",
        "http://plans.example.com/a site/",
        "http://plans.example.com/\u00e9/",
    ],
)
def test_a_site_address_that_is_no_web_address_is_named(site_url: str, tmp_path: Path):
    """
    With a message of basstler's own, not the error of what would have read it.
    """
    remotes = publish_registry(tmp_path / "registry", {}, site_url=site_url)

    with pytest.raises(RankingUnreadable) as refused:
        PublishedRanking(registry=NOTES_REPOSITORY).read(remote_root=str(remotes))

    assert refused.value.failure is None
    assert SiteProjectLocation.PLAN_HUB.name in refused.value.suggest_correction()


@pytest.mark.parametrize(
    "target",
    ["ftp://plans.example.com/", "http://[plans/", "http://plans.example.com:port/"],
)
def test_a_redirect_to_what_is_no_web_address_is_not_followed(
    target: str, tmp_path: Path
):
    """
    The refusal says that the site redirects there.
    """

    class MisdirectedSite(BaseHTTPRequestHandler):
        """
        Redirects every read to the target.
        """

        def do_GET(self) -> None:
            """
            Redirect the read.
            """
            self.send_response(HTTPStatus.FOUND)
            self.send_header("Location", target)
            self.end_headers()

    for site_url in answering(MisdirectedSite):
        remotes = publish_registry(tmp_path / "registry", {}, site_url=site_url)

        with pytest.raises(RankingUnreadable) as refused:
            PublishedRanking(registry=NOTES_REPOSITORY).read(remote_root=str(remotes))

        assert refused.value.failure.status == HTTPStatus.FOUND


@pytest.mark.parametrize(
    "site_url",
    ["plans.example.com", "ftp://plans.example.com/", "http://plans.example.com/a b/"],
)
def test_an_address_that_is_no_web_address_is_left_out_of_the_message(site_url: str):
    """
    The refusal names the registry whose hub file holds it.
    """
    message = RankingUnreadable(
        registry=NOTES_REPOSITORY, site_url=site_url
    ).error_message()

    assert site_url not in message
    assert str(NOTES_REPOSITORY) in message


@pytest.mark.parametrize("directory", ["a site", "\u00e9t\u0119"])
def test_a_redirect_whose_path_needs_encoding_is_followed(
    directory: str, served_site_url: str, built_site: Path, tmp_path: Path
):
    """
    A space or a letter outside ASCII, sent as it is.
    """
    published = built_site / SiteFile.RECOMMENDATIONS
    (built_site / directory).mkdir()
    (built_site / directory / published.name).write_bytes(published.read_bytes())
    target = f"{served_site_url}{directory}/{published.name}"

    class MovedSite(BaseHTTPRequestHandler):
        """
        Redirects to the file under the directory.
        """

        def do_GET(self) -> None:
            """
            Redirect the read.
            """
            self.send_response(HTTPStatus.FOUND)
            self.send_header("Location", target.encode().decode("latin-1"))
            self.end_headers()

    published.unlink()
    for site_url in answering(MovedSite):
        remotes = publish_registry(tmp_path / "registry", {}, site_url=site_url)

        ranking = PublishedRanking(registry=NOTES_REPOSITORY).read(
            remote_root=str(remotes)
        )

    assert ranking.days_by_basis


def test_a_host_name_outside_ascii_is_read(
    built_site: Path,
    recommendations: Recommendations,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    Through a proxy, which is asked for the name in its ASCII form.
    """

    class Proxy(SimpleHTTPRequestHandler):
        """
        Answers every host with the built site.
        """

        def do_GET(self) -> None:
            """
            Serve the read.
            """
            assert self.path.isascii()
            self.path = f"/{SiteFile.RECOMMENDATIONS.as_posix()}"
            super().do_GET()

    remotes = publish_registry(
        tmp_path / "registry", {}, site_url="http://pl\u00e4ns.example/"
    )
    for proxy_url in answering(partial(Proxy, directory=built_site)):
        monkeypatch.setenv("http_proxy", proxy_url)
        monkeypatch.setenv("no_proxy", "127.0.0.1")

        ranking = PublishedRanking(registry=NOTES_REPOSITORY).read(
            remote_root=str(remotes)
        )

    assert ranking == recommendations


@pytest.mark.parametrize(
    "moved_to",
    [
        "http://pl\u00e4ns.example/recommendations.json",
        "//pl\u00e4ns.example/recommendations.json",
        "http://plans\u00b9.example/recommendations.json",
        "http://pl\u00e4ns.example?part=1",
        "http://\u4f8b\u3048.example/",
        "//\u4f8b\u3048.example/",
        "http://plans\u3002example/",
        "http://" + "\u00e4" * 70 + ".example/",
        "http://stra\u00dfe.example/",
        "http://%E4%BE%8B.example/",
        "//stra%C3%9Fe.example/",
    ],
)
def test_a_redirect_to_a_host_name_outside_ascii_is_not_followed(
    moved_to: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    A request takes such a name neither as it is nor percent-encoded.
    """

    class MovedHost(BaseHTTPRequestHandler):
        """
        Redirects every read to the other host.
        """

        def do_GET(self) -> None:
            """
            Redirect the read.
            """
            self.send_response(HTTPStatus.FOUND)
            self.send_header("Location", moved_to.encode().decode("latin-1"))
            self.end_headers()

    monkeypatch.delenv("http_proxy", raising=False)
    monkeypatch.delenv("HTTP_PROXY", raising=False)
    looked_up = set()
    look_up = socket.getaddrinfo

    def record_look_up(host: str, *arguments: object) -> list:
        """
        Look the host up, noting its name.
        """
        looked_up.add(host)
        return look_up(host, *arguments)

    monkeypatch.setattr(socket, "getaddrinfo", record_look_up)
    for site_url in answering(MovedHost):
        remotes = publish_registry(tmp_path / "registry", {}, site_url=site_url)

        with pytest.raises(RankingUnreadable) as refused:
            PublishedRanking(registry=NOTES_REPOSITORY).read(remote_root=str(remotes))

    assert refused.value.failure.status == HTTPStatus.FOUND
    assert looked_up == {urlsplit(site_url).hostname}


def test_an_answer_that_ends_early_is_a_failed_read(built_site: Path, tmp_path: Path):
    """
    Asked again, and reported as no answer rather than as no ranking.
    """
    published = (built_site / SiteFile.RECOMMENDATIONS).read_bytes()
    asked = []

    class CutOffSite(BaseHTTPRequestHandler):
        """
        Announces the whole file and sends half of it.
        """

        def do_GET(self) -> None:
            """
            Answer with the first half.
            """
            asked.append(self.path)
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Length", str(len(published)))
            self.end_headers()
            self.wfile.write(published[: len(published) // 2])

    for site_url in answering(CutOffSite):
        remotes = publish_registry(tmp_path / "registry", {}, site_url=site_url)

        with pytest.raises(RankingUnreadable) as refused:
            PublishedRanking(
                registry=NOTES_REPOSITORY,
                retry_policy=RetryPolicy(retries=1, first_delay=timedelta(0)),
            ).read(remote_root=str(remotes))

    assert isinstance(refused.value.failure, GitHubUnreachableError)
    assert len(asked) == 2


def test_only_so_much_of_a_site_s_file_is_read(served_site_url: str, built_site: Path):
    """
    A file without an end does not fill the memory.
    """
    published = (built_site / SiteFile.RECOMMENDATIONS).read_bytes()

    answer = SiteFileClient(
        api_root=served_site_url.rstrip("/"), longest_body_length=10
    ).attempt_get(path=SiteFile.RECOMMENDATIONS.as_posix())

    assert len(published) > 10
    assert answer.body == published[:10]


# %% the day for other programs


def printed_day(
    site_directory: Path, capsys: pytest.CaptureFixture[str], *options: str
) -> str:
    """
    :param site_directory: The directory a ranking site was built into.
    :param capsys: What catches the command's output.
    :param options: What ``next`` is called with besides the site's ranking file.
    :return: What it prints.
    """
    ranking_path = (site_directory / SiteFile.RECOMMENDATIONS).as_posix()
    recommender_app(
        ["next", "--ranking", ranking_path, *options], result_action="return_value"
    )
    return capsys.readouterr().out


def queue_on_the_hub(site_directory: Path, day: DayQueue) -> str:
    """
    :param site_directory: The directory a ranking site was built into.
    :param day: One of the ranking's days.
    :return: The part of the hub's page showing the day's queue.
    """
    page = TextFile(path=site_directory / SiteFile.PAGE).read()
    _, _, queue = page.partition(
        f'{RankingPanelAttribute.DAY_QUEUE}="{day.identifier}"'
    )
    return queue.partition(f"{RankingPanelAttribute.DAY_QUEUE}=")[0]


def test_a_day_holds_the_same_tasks_wherever_it_is_shown(
    built_site: Path, capsys: pytest.CaptureFixture[str]
):
    """
    As text, as JSON, on the hub's page and on a phone's widget, in one order.
    """
    day_list = DayList.from_json(
        data=json.loads(printed_day(built_site, capsys, "--json"))
    )
    text = printed_day(built_site, capsys)
    queue = queue_on_the_hub(
        built_site, published_recommendations(built_site).diverse_day
    )
    widget = json.loads(TextFile(path=built_site / SiteFile.PHONE_WIDGET).read())

    titles = [task.title for task in day_list.tasks]
    assert len(titles) == 2
    assert text.rstrip("\n") == day_list.text
    assert [
        text.count(f"{place}. {title}") for place, title in enumerate(titles, 1)
    ] == [
        1,
        1,
    ]
    assert queue.count("<h3>") == len(titles)
    assert sorted(titles, key=lambda title: queue.index(html.escape(title))) == titles
    assert [task["title"] for task in widget["tasks"]] == titles


def test_a_plan_item_s_task_is_written_for_other_programs(
    recommendations: Recommendations,
):
    """
    Under the name its plan gives it, with the repository its pull request is on.
    """
    day = recommendations.diverse_day
    published = day.tasks[0]
    size_bucket = PriorityPolicy.from_yaml(text=POLICY_TEXT).size_buckets[0]
    elsewhere = PullRequestReference(
        repository=Repository(owner="acme", name="parts"), number=3
    )
    task = dataclasses.replace(
        published,
        title=f"Follow {NOTES_REPOSITORY}",
        pull_request_url=elsewhere.url,
        focus_areas=("speed",),
        size_bucket=size_bucket,
        points=size_bucket.points,
    )
    ranking = dataclasses.replace(recommendations, tasks=(task,))

    [written] = ranking.day_list_of(day=dataclasses.replace(day, tasks=(task,))).tasks

    assert written == DayTask(
        work=published.work,
        title=task.title,
        repositories=(NOTES_REPOSITORY, elsewhere.repository),
        focus_areas=task.focus_areas,
        kind=task.kind,
        owner_step=task.owner_step,
        state=ItemStatus.NOT_STARTED
        if task.starts_new_work
        else ItemStatus.IN_PROGRESS,
        size=size_bucket.name,
        points=size_bucket.points,
        reasons=(TaskReason(text=task.actionable_because, url=elsewhere.url),),
        offer=task.offer.written,
        page_url=task.page_url,
        pull_request_url=elsewhere.url,
    )


def test_the_repositories_a_task_names_follow_its_own(
    recommendations: Recommendations,
):
    """
    Each once, whichever text names it; one named by its bare name only when known.
    """
    parts, tools = (Repository(owner="acme", name=name) for name in ("parts", "tools"))
    task = dataclasses.replace(
        recommendations.tasks[0],
        title=f"Follow {parts}#3 with {tools} in {NOTES_REPOSITORY}",
        pull_request_url=f"{parts.url}/pull/4",
    )
    offer = task.offer.written

    assert task.repositories_named(offer=offer, known=()) == (NOTES_REPOSITORY, parts)
    assert task.repositories_named(offer=offer, known=(tools,)) == (
        NOTES_REPOSITORY,
        parts,
        tools,
    )


def test_the_tasks_ranked_after_the_day_s_are_listed_apart(
    recommendations: Recommendations,
):
    """
    As many as asked for, in rank order.
    """
    first, second = recommendations.tasks
    day = dataclasses.replace(recommendations.diverse_day, tasks=(second,))
    shorter_day = dataclasses.replace(day, tasks=())

    day_list = recommendations.day_list_of(day=day)
    cut_short = recommendations.day_list_of(day=shorter_day, next_task_count=1)

    assert [task.work for task in day_list.tasks] == [second.work]
    assert [task.work for task in day_list.next_tasks] == [first.work]
    assert [task.work for task in cut_short.next_tasks] == [first.work]


def test_what_to_fix_is_said_of_the_listed_tasks_and_the_policy(
    recommendations: Recommendations,
):
    """
    A finding about a task no program is shown would name work out of nowhere.
    """
    finding = RankingFinding(message="It names no kind", correction="set one")
    listed, unlisted = (
        dataclasses.replace(task, findings=(finding,))
        for task in recommendations.tasks[:2]
    )
    ranking = dataclasses.replace(
        recommendations,
        tasks=(listed, unlisted),
        slots_without_source=("reading",),
    )

    day_list = ranking.day_list_of(
        day=dataclasses.replace(ranking.diverse_day, tasks=(listed,)),
        next_task_count=0,
    )

    assert day_list.findings == (
        DayFinding(
            message=finding.message, correction=finding.correction, work=listed.work
        ),
        DayFinding(message=ranking.missing_sources_notice, correction="", work=None),
    )


# %% what the ranking was made from


def test_the_ranking_says_for_whom_and_from_what_it_was_made(
    hub_site: HubSite,
    pull_request_source: RecordedPullRequestSource,
    tmp_path: Path,
):
    """
    The registry is the one repository ranked; one of its plans is not valid, so the site
    leaves it out.
    """
    pull_request_source.reading_account = GitHubAccount(
        login="the-owner", account_id=4711
    )
    pull_request_source.visibilities[NOTES_REPOSITORY] = RepositoryVisibility.PUBLIC

    summary = hub_site.build(output=tmp_path / "site")

    origin = published_recommendations(tmp_path / "site").origin
    [work] = [
        site.work_for(owner=None) for site in hub_site.built_repositories.values()
    ]
    assert origin == RankingOrigin(
        account_id=4711,
        basstler_version=InstalledBuild.read(
            distribution=Distribution.RECOMMENDER
        ).version,
        repositories=(
            RankedRepository(
                repository=NOTES_REPOSITORY,
                visibility=RepositoryVisibility.PUBLIC,
                plan_ids=tuple(resolver.plan.id for resolver in work.plans),
            ),
        ),
        unread=tuple(
            UnreadWork(
                repository=page.repository, plan_id=page.plan_id, reason=page.reason
            )
            for page in summary.skipped_pages
        ),
    )
    assert len(origin.unread) > 0


def test_each_task_of_the_ranking_names_its_work_and_areas(
    built_site: Path, hub_site: HubSite
):
    """
    An issue serves no area; a plan item's are those its plan gives it.
    """
    written = json.loads(TextFile(path=built_site / SiteFile.RECOMMENDATIONS).read())
    areas_by_work = {
        f"{NOTES_REPOSITORY}:{resolver.plan.id}/{item.identifier}": item.focus
        for site in hub_site.built_repositories.values()
        for resolver in site.work_for(owner=None).plans
        for item in resolver.plan.items
    }
    issue_work = f"{NOTES_REPOSITORY}#{UNASSIGNED_ISSUE.number}"

    named = {task["work"]: task["focus_areas"] for task in written["tasks"]}

    assert named == {
        **{work: list(areas_by_work[work]) for work in named if work != issue_work},
        issue_work: [],
    }


# %% what the day is filled again from


def shared_week_policy() -> PriorityPolicy:
    """
    :return: A policy with a weekly share, giving three slots to new work.
    """
    return dataclasses.replace(
        PriorityPolicy.from_yaml(text=POLICY_TEXT),
        focus_areas=(FocusArea(name="writing"), FocusArea(name="tooling")),
        weekly_targets=(
            WeeklyTarget(focus_area_name="writing", least_point_share_of_the_week=0.7),
        ),
        daily_queue=DailyQueue(
            maximum_point_budget_for_the_day=5,
            slots=(
                TaskSourceSlotsOfTheDay(
                    task_source_name="startable-item", slot_count=3
                ),
            ),
        ),
    )


def new_items() -> list[dict[str, Any]]:
    """
    :return: New work of both areas, more than :func:`shared_week_policy` gives a day.
    """
    return [
        manifest_item("first", size="S", focus="tooling"),
        manifest_item("second", size="S", focus="tooling"),
        manifest_item("third", size="S", focus="writing"),
        manifest_item("fourth", size="L", focus="writing"),
        manifest_item("fifth", size="M", focus="writing"),
    ]


def ranking_of_new_items(
    tmp_path: Path, pull_request_source: RecordedPullRequestSource, **site: Any
) -> Recommendations:
    """
    :param tmp_path: An empty directory.
    :param pull_request_source: What GitHub answers.
    :param site: The fields of the site to replace.
    :return: The ranking of :func:`new_items` by :func:`shared_week_policy`, read back from the
        file the site's build wrote.
    """
    plan = minimal_plan(items=new_items())
    remotes = publish_registry(
        tmp_path / "remotes",
        {Path(PLAN_UNDER_TEST_ID) / PlanDocument.MANIFEST: yaml.safe_dump(plan)},
    )
    dataclasses.replace(
        hub_site_over(remotes, pull_request_source),
        **{
            "priority_policy": shared_week_policy(),
            **site,
        },
    ).build(output=tmp_path / "site")
    return published_recommendations(tmp_path / "site")


def item_identifiers(day: DayQueue) -> list[str]:
    """
    :param day: A day of :func:`new_items`.
    :return: The id of each item it holds, in its order.
    """
    return [task.work.rpartition("/")[2] for task in day.tasks]


@pytest.mark.parametrize(
    ("left_out", "expected"),
    [
        ((), ["third", "first", "fifth"]),
        (("first",), ["third", "second", "fifth"]),
        (("third",), ["fifth", "first", "second"]),
        (("first", "second"), ["third", "fifth"]),
    ],
    ids=["nothing", "a task", "the task first of its area", "a whole area"],
)
def test_a_day_without_some_work_is_filled_by_the_rules_that_filled_the_first(
    left_out: tuple[str, ...],
    expected: list[str],
    tmp_path: Path,
    pull_request_source: RecordedPullRequestSource,
):
    """
    The policy's shares, slots and budget decide what takes a free place.
    """
    ranking = ranking_of_new_items(tmp_path, pull_request_source)
    names = {
        identifier: f"{NOTES_REPOSITORY}:{PLAN_UNDER_TEST_ID}/{identifier}"
        for identifier in left_out
    }

    day = RefilledDay(
        recommendations=ranking, left_out=frozenset(names.values())
    ).day_queue

    assert item_identifiers(day) == expected
    assert (day == ranking.diverse_day) is (not left_out)


def test_a_task_stacked_on_work_left_out_is_not_taken_before_it(
    recommendations: Recommendations,
):
    """
    The day holds both while neither is left out.
    """
    base, stacked = recommendations.diverse_day.tasks
    stacked_ranking = dataclasses.replace(
        recommendations,
        refill=dataclasses.replace(
            recommendations.refill,
            stacked_work=(StackedWork(work=stacked.work, stacked_on=(base.work,)),),
        ),
    )

    def day_without(*left_out: str) -> tuple[RecommendedTask, ...]:
        """
        :param left_out: The work left out.
        :return: The tasks of the day filled again.
        """
        return RefilledDay(
            recommendations=stacked_ranking, left_out=frozenset(left_out)
        ).day_queue.tasks

    assert day_without() == (base, stacked)
    assert stacked not in day_without(base.work)


class PolicyHome(StrEnum):
    """
    Where a build read its policy from.
    """

    PUBLIC_REPOSITORY = "a public repository"
    """
    Everyone can read the policy there.
    """

    PRIVATE_REPOSITORY = "a private repository"
    """
    Only its owner can.
    """

    UNKNOWN = "an unknown place"
    """
    The build was not told.
    """


@pytest.mark.parametrize(
    ("home", "is_shown"),
    [
        (PolicyHome.PUBLIC_REPOSITORY, True),
        (PolicyHome.PRIVATE_REPOSITORY, False),
        (PolicyHome.UNKNOWN, False),
    ],
)
def test_a_public_site_shows_the_rules_of_a_public_policy_only(
    home: PolicyHome,
    is_shown: bool,
    tmp_path: Path,
    pull_request_source: RecordedPullRequestSource,
):
    """
    Neither slots nor weekly shares come from a repository that is not public.
    """
    ranking = ranking_of_new_items(
        tmp_path,
        pull_request_source,
        policy_repository={
            PolicyHome.PUBLIC_REPOSITORY: NOTES_REPOSITORY,
            PolicyHome.PRIVATE_REPOSITORY: SiteRepository.PRIVATE.value,
            PolicyHome.UNKNOWN: None,
        }[home],
        publication_scope=PublicRepositoriesOnly(
            github=visibility_client(
                public=[NOTES_REPOSITORY], private=[SiteRepository.PRIVATE.value]
            )
        ),
    )

    policy = shared_week_policy()
    shown = DayFillingRules(
        slots=policy.daily_queue.slots, weekly_targets=policy.weekly_targets
    )
    assert ranking.refill.rules == (shown if is_shown else None)


def test_a_public_site_shows_the_rules_of_the_default_policy(
    tmp_path: Path, pull_request_source: RecordedPullRequestSource
):
    """
    basstler ships them, so they come from nobody's repository.
    """
    policy = DefaultPriorityPolicy.read_shipped()

    ranking = ranking_of_new_items(
        tmp_path,
        pull_request_source,
        priority_policy=policy,
        policy_repository=SiteRepository.PRIVATE.value,
        publication_scope=PublicRepositoriesOnly(
            github=visibility_client(public=[NOTES_REPOSITORY])
        ),
    )

    assert ranking.refill.rules == DayFillingRules.from_policy(policy=policy)


def test_what_the_day_is_filled_again_from_changes_nothing_shown(
    recommendations: Recommendations, hub_site: HubSite, built: SiteSummary
):
    """
    The hub's page, the phone's widget and the day's list read the same with and without
    it, and a file without it is still read.
    """
    written = recommendations.to_json()
    assert written.pop("refill") is not None
    without = Recommendations.from_published_file(content=json.dumps(written))

    def shown(ranking: Recommendations) -> tuple[str, Any, str, Any]:
        """
        :param ranking: A ranking.
        :return: Everything a build or a command shows of it.
        """
        day_list = ranking.day_list_of(day=ranking.diverse_day)
        return (
            HubPage(
                site=built,
                site_assets=SampleSiteAssets.SAMPLE_SITE.value,
                ranking_panel=RankingPanel(
                    recommendations=ranking, file_url=RANKING_FILE_URL
                ),
            ).render(),
            PhoneWidgetComposer(address=hub_site.address)
            .compose(recommendations=ranking)
            .to_json(),
            day_list.text,
            day_list.to_json(),
        )

    assert without == dataclasses.replace(recommendations, refill=None)
    assert shown(without) == shown(recommendations)


def test_a_ranking_with_a_part_this_release_does_not_know_is_read(
    recommendations: Recommendations,
):
    """
    So a release before the refill reads a file that holds one.
    """
    written = {**recommendations.to_json(), "part_of_a_later_release": {}}

    assert (
        Recommendations.from_published_file(content=json.dumps(written))
        == recommendations
    )


# %% the registry's policy


def test_the_registrys_policy_is_read_from_its_notes(registry_remotes: Path):
    """
    The policy is the one the notes' file holds.
    """
    policy = HubSite.read_priority_policy(
        registry=NOTES_REPOSITORY, remote_root=str(registry_remotes)
    )
    assert policy == PriorityPolicy.from_yaml(text=POLICY_TEXT)


def test_a_registry_without_a_policy_file_gives_the_default_policy(
    dataset_remotes: Path,
):
    """
    The dataset's notes hold plans and no policy.
    """
    assert (
        HubSite.read_priority_policy(
            registry=NOTES_REPOSITORY, remote_root=str(dataset_remotes)
        )
        == DefaultPriorityPolicy.read_shipped()
    )


def test_a_registrys_invalid_policy_is_refused(tmp_path: Path):
    """
    The default never stands in for a file that breaks a rule.
    """
    publish_notes(
        tmp_path,
        NOTES_REPOSITORY,
        {
            Path(RecommenderProjectLocation.PRIORITY_POLICY.name): TextFile(
                path=PriorityPolicyFile.REPEATED_KIND.value
            ).read()
        },
    )

    with pytest.raises(pydantic.ValidationError):
        HubSite.read_priority_policy(
            registry=NOTES_REPOSITORY, remote_root=str(tmp_path)
        )


# %% the published ranking


def test_the_build_publishes_every_task_first_ranked_first(
    recommendations: Recommendations,
):
    """
    The issue ranks as a bug before the open item, which names no kind; the second
    plan's item is not startable behind a draft.
    """
    assert [task.title for task in recommendations.tasks] == [
        UNASSIGNED_ISSUE.title,
        OPEN_ITEM.title,
    ]


def test_a_plan_items_task_links_its_card_and_gives_the_cards_command(
    hub_site: HubSite, recommendations: Recommendations
):
    """
    The task's page is the item's card on its plan's page, and its command the one that
    card offers.
    """
    task = recommendations.tasks[1]
    plan = hub_site.built_repositories[NOTES_REPOSITORY].published_plans[SitePlan.FIRST]
    action = plan.page.cards_by_identifier[OPEN_ITEM.identifier].action
    assert (task.page_url, task.action_label, task.command) == (
        hub_site.address.item_url(
            repository=NOTES_REPOSITORY,
            plan_identifier=SitePlan.FIRST,
            item_identifier=OPEN_ITEM.identifier,
        ),
        action.label,
        action.invocation.command_line,
    )


def test_a_stage_of_an_item_whose_status_still_says_not_started_gives_the_resolve_command(
    tmp_path: Path, pull_request_source: RecordedPullRequestSource
):
    """
    The item's pull request is already open while ``plan.yaml`` still records the item
    as not started.

    Its card would start it; its pull request's stage is resolved instead.
    """
    plans = dataset_plans()
    manifest_path = Path(SitePlan.FIRST) / PlanDocument.MANIFEST
    manifest = yaml.safe_load(plans[manifest_path])
    for item in manifest[ManifestKey.ITEMS.key]:
        if item[ManifestKey.IDENTIFIER.key] == OPEN_ITEM.identifier:
            item[ManifestKey.STATUS.key] = ItemStatus.NOT_STARTED.value
    plans[manifest_path] = yaml.safe_dump(manifest)
    site = hub_site_over(
        publish_registry(tmp_path / "remotes", plans), pull_request_source
    )
    site.build(output=tmp_path / "site")

    (task,) = published_recommendations(tmp_path / "site").tasks
    action = ResolveAction(
        label=ResolveLabel.RESOLVE,
        plan_id=SitePlan.FIRST,
        item_identifier=OPEN_ITEM.identifier,
        difficulty=OPEN_ITEM.difficulty,
    )
    assert (task.action_label, task.command) == (
        action.label,
        action.invocation.command_line,
    )


def test_a_task_links_the_page_its_plan_is_published_under(
    tmp_path: Path, pull_request_source: RecordedPullRequestSource
):
    """
    The first plan is kept in a directory not named after its id, which its page is
    published under.
    """
    directory_name = "kept-under-another-name"
    plans = {
        Path(directory_name) / path.relative_to(SitePlan.FIRST): text
        for path, text in dataset_plans().items()
        if path.is_relative_to(SitePlan.FIRST)
    }
    site = hub_site_over(
        publish_registry(tmp_path / "remotes", plans), pull_request_source
    )
    site.build(output=tmp_path / "site")

    (task,) = published_recommendations(tmp_path / "site").tasks
    assert task.page_url == site.address.item_url(
        repository=NOTES_REPOSITORY,
        plan_identifier=directory_name,
        item_identifier=OPEN_ITEM.identifier,
    )


def test_an_issues_task_links_the_issue_and_gives_no_command(
    recommendations: Recommendations,
):
    """
    No plan item holds the issue, so nothing starts or resolves it.
    """
    task = recommendations.tasks[0]
    assert (task.page_url, task.action_label, task.command) == (
        UNASSIGNED_ISSUE.url,
        None,
        None,
    )


def test_an_issue_title_cut_inside_an_emoji_ends_in_a_question_mark(
    hub_site: HubSite,
    pull_request_source: RecordedPullRequestSource,
    tmp_path: Path,
):
    """
    JSON can hold half of a character pair, which no page written as UTF-8 can.
    """
    cut_title = "Cut here "
    pull_request_source.issues[NOTES_REPOSITORY] = [
        dataclasses.replace(UNASSIGNED_ISSUE, title=f"{cut_title}\ud83d")
    ]

    hub_site.build(output=tmp_path / "site")

    assert f"{cut_title}?" in TextFile(path=tmp_path / "site" / SiteFile.PAGE).read()


def test_a_pull_requests_task_links_its_pull_request(
    hub_site: HubSite, recommendations: Recommendations
):
    """
    The item's card is the task's page; its open pull request is linked beside it.
    """
    plan = hub_site.built_repositories[NOTES_REPOSITORY].published_plans[SitePlan.FIRST]
    [item] = [
        item
        for item in plan.dependencies.plan.items
        if item.identifier == OPEN_ITEM.identifier
    ]
    assert recommendations.tasks[1].pull_request_url == item.pull_request_reference.url


def test_a_task_without_a_pull_request_links_none(recommendations: Recommendations):
    """
    An issue's task has no pull request.
    """
    assert recommendations.tasks[0].pull_request_url is None


def test_a_task_is_published_with_the_source_that_drew_it(
    recommendations: Recommendations,
):
    """
    The issue comes from the issues, the open item from the pull request stages.
    """
    assert [task.task_source_name for task in recommendations.tasks] == [
        IssueTask.source_name,
        PullRequestStageTask.source_name,
    ]


def test_an_item_of_another_plan_waiting_on_a_task_counts_as_its_leverage(
    recommendations: Recommendations,
):
    """
    The second plan's one item depends on the open item.
    """
    assert recommendations.tasks[1].leverage == 1


def test_an_item_of_another_plan_is_freed_by_the_only_task_it_waits_on(
    recommendations: Recommendations,
):
    """
    The second plan's one item depends on the open item and on nothing else.
    """
    assert recommendations.tasks[1].freed_item_count == 1


def test_the_days_queue_is_published_in_the_order_of_the_policys_slots(
    recommendations: Recommendations,
):
    """
    The policy lists the pull request stages' slots before the issues'.
    """
    assert recommendations.diverse_day.tasks == (
        recommendations.tasks[1],
        recommendations.tasks[0],
    )


def test_the_queue_of_each_choice_of_day_is_published(
    recommendations: Recommendations,
):
    """
    The published days are the ranker's choices, the diverse day first.
    """
    choices = WorkRanker(policy=PriorityPolicy.from_yaml(text=POLICY_TEXT)).day_choices
    assert [(day.basis, day.label) for day in recommendations.day_queues] == [
        (choice.basis, choice.label) for choice in choices
    ]


def test_the_diverse_day_is_offered_first(recommendations: Recommendations):
    """
    The hub's choice of day opens on the diverse day.
    """
    assert recommendations.day_queues[0] == recommendations.diverse_day


def test_the_days_point_budget_is_the_policys(recommendations: Recommendations):
    """
    The budget is read from the policy the build ranked by.
    """
    policy = PriorityPolicy.from_yaml(text=POLICY_TEXT)
    assert (
        recommendations.maximum_point_budget_for_the_day
        == policy.daily_queue.maximum_point_budget_for_the_day
    )


@pytest.mark.parametrize(
    ("changed_plan", "plan_fields", "item_fields", "reason"),
    [
        pytest.param(
            SitePlan.SECOND,
            {},
            {
                ManifestKey.DEPENDS_ON.key: [],
                ManifestKey.BLOCKERS.key: ["Which of the two layouts to keep."],
            },
            WaitingReason.BLOCKER,
            id="held by a blocker",
        ),
        pytest.param(
            SitePlan.FIRST,
            {
                ManifestKey.HANDED_OVER.key: HandoverRecord(
                    receiver_login="receiver"
                ).manifest_entry
            },
            {},
            WaitingReason.HANDED_OVER,
            id="waiting on work handed over without a pull request",
        ),
    ],
)
def test_a_plan_item_that_waits_links_its_card(
    changed_plan: SitePlan,
    plan_fields: dict[str, Any],
    item_fields: dict[str, Any],
    reason: WaitingReason,
    tmp_path: Path,
    pull_request_source: RecordedPullRequestSource,
):
    """
    The second plan's one item depends on the first plan's open item, unless its fields
    say otherwise.
    """
    plans = dataset_plans()
    manifest_path = Path(changed_plan) / PlanDocument.MANIFEST
    manifest = yaml.safe_load(plans[manifest_path]) | plan_fields
    for item in manifest[ManifestKey.ITEMS.key]:
        item.update(item_fields)
    plans[manifest_path] = yaml.safe_dump(manifest)
    [waiting_item] = yaml.safe_load(
        plans[Path(SitePlan.SECOND) / PlanDocument.MANIFEST]
    )[ManifestKey.ITEMS.key]
    site = hub_site_over(
        publish_registry(tmp_path / "remotes", plans), pull_request_source
    )
    site.build(output=tmp_path / "site")

    [waiting] = published_recommendations(tmp_path / "site").waiting

    assert (waiting.reason, waiting.page_url) == (
        reason,
        site.address.item_url(
            repository=NOTES_REPOSITORY,
            plan_identifier=SitePlan.SECOND,
            item_identifier=waiting_item[ManifestKey.IDENTIFIER.key],
        ),
    )


def test_an_issue_assigned_to_someone_else_is_published_as_waiting(
    recommendations: Recommendations,
):
    """
    It is no task, and says what it waits on.
    """
    assert recommendations.waiting == (
        WaitingWork(
            repository=NOTES_REPOSITORY,
            title=ASSIGNED_ISSUE.title,
            page_url=ASSIGNED_ISSUE.url,
            reason=WaitingReason.ASSIGNEE,
        ),
    )


def test_the_ranking_carries_the_time_the_site_was_built(
    hub_site: HubSite, recommendations: Recommendations
):
    """
    The pages read the ranking's age from its file.
    """
    assert recommendations.built_at == hub_site.built_at


def test_the_ranking_carries_the_policys_awaiting_review_limit(
    recommendations: Recommendations,
):
    """
    The limit is read from the policy the build ranked by.
    """
    policy = PriorityPolicy.from_yaml(text=POLICY_TEXT)
    assert recommendations.awaiting_review_limit == policy.awaiting_review_limit


def test_each_task_is_published_with_its_place_in_the_ranking(
    recommendations: Recommendations,
):
    """
    The first ranked task is the first.
    """
    assert [task.rank for task in recommendations.tasks] == list(
        range(1, len(recommendations.tasks) + 1)
    )


def test_a_task_says_whether_it_starts_new_work(recommendations: Recommendations):
    """
    The issue starts new work; moving the open item's pull request on does not.
    """
    assert [task.starts_new_work for task in recommendations.tasks] == [
        IssueTask.starts_new_work,
        PullRequestStageTask.starts_new_work,
    ]


# %% pull requests stacked across a plan the repository does not publish

LOWEST_ITEM = "lowest-item"
"""
The second plan's item whose pull request the first plan's open item is stacked on.
"""


def second_plan_stacked_through(open_item: ItemReference) -> dict[Path, str]:
    """
    :param open_item: The first plan's open item, as the second plan names it.
    :return: The second plan's file, by its path inside the plans directory: its item
        depends on the open item, and it holds :data:`LOWEST_ITEM`.
    """
    manifest_path = Path(SitePlan.SECOND) / PlanDocument.MANIFEST
    manifest = yaml.safe_load(dataset_plans()[manifest_path])
    [highest] = manifest[ManifestKey.ITEMS.key]
    highest[ManifestKey.PULL_REQUEST_NUMBER.key] = 4
    highest[ManifestKey.DEPENDS_ON.key] = [open_item.text]
    manifest[ManifestKey.ITEMS.key].append(
        manifest_item(LOWEST_ITEM, pull_request_number=3)
    )
    return {manifest_path: yaml.safe_dump(manifest)}


def lowest_item_leverage(
    remote_root: Path, pull_request_source: RecordedPullRequestSource, output: Path
) -> int:
    """
    Build the site while the second plan's item is stacked on the first plan's open
    item, which is stacked on :data:`LOWEST_ITEM`.

    :param remote_root: The directory :func:`publish_registry` filled.
    :param pull_request_source: The live state of the first plan's pull requests.
    :param output: The directory to build into.
    :return: The leverage the ranking gives :data:`LOWEST_ITEM`.
    """
    for number, base in ((2, LOWEST_ITEM), (3, "main"), (4, OPEN_ITEM.branch)):
        pull_request_source.records[
            PullRequestReference(repository=PLAN_REPOSITORY, number=number)
        ] = PullRequestRecord(state=RestPullRequestState.OPEN, draft=True, base=base)
    hub_site_over(remote_root, pull_request_source).build(output=output)
    [leverage] = [
        task.leverage
        for task in published_recommendations(output).tasks
        if task.title == manifest_item(LOWEST_ITEM)[ManifestKey.TITLE.key]
    ]
    return leverage


def test_a_stack_through_a_plan_that_fails_validation_is_counted(
    tmp_path: Path, pull_request_source: RecordedPullRequestSource
):
    """
    The first plan is left out of the site, its track naming a wave it does not have.
    """
    open_item = ItemReference(
        item_identifier=OPEN_ITEM.identifier, plan_id=SitePlan.FIRST
    )
    plans = dataset_plans() | second_plan_stacked_through(open_item)
    manifest_path = Path(SitePlan.FIRST) / PlanDocument.MANIFEST
    manifest = yaml.safe_load(plans[manifest_path])
    for track in manifest[ManifestKey.TRACKS.key]:
        track[ManifestKey.WAVE.key] = "unknown-wave"
    plans[manifest_path] = yaml.safe_dump(manifest)

    remote_root = publish_registry(tmp_path / "remotes", plans)
    assert (
        lowest_item_leverage(remote_root, pull_request_source, tmp_path / "site") == 2
    )


def test_a_stack_through_a_plan_in_another_repositorys_notes_is_counted(
    tmp_path: Path, pull_request_source: RecordedPullRequestSource
):
    """
    The first plan is kept in the notes of another repository the hub lists.
    """
    open_item = item_in_other_repository(OPEN_ITEM.identifier, SitePlan.FIRST)
    remote_root = publish_registry(
        tmp_path / "remotes",
        second_plan_stacked_through(open_item),
        listed=(NOTES_REPOSITORY, open_item.notes_repository),
    )
    manifest_path = Path(SitePlan.FIRST) / PlanDocument.MANIFEST
    publish_notes(
        remote_root,
        open_item.notes_repository,
        {manifest_path: dataset_plans()[manifest_path]},
    )
    assert (
        lowest_item_leverage(remote_root, pull_request_source, tmp_path / "site") == 2
    )


# %% work in progress against the limit


def waiting_for(*reasons: WaitingReason) -> tuple[WaitingWork, ...]:
    """
    :param reasons: What each piece of waiting work waits on.
    :return: One piece of waiting work per reason.
    """
    return tuple(
        WaitingWork(
            repository=NOTES_REPOSITORY,
            title=f"waiting {position}",
            page_url=f"{SiteSampleText.SITE_URL}{position}",
            reason=reason,
        )
        for position, reason in enumerate(reasons)
    )


def test_only_pull_requests_waiting_for_review_count_against_the_limit(
    recommendations: Recommendations,
):
    """
    Of two pull requests waiting for review, one whose checks run and an assigned issue,
    the two count.
    """
    ranking = dataclasses.replace(
        recommendations,
        waiting=waiting_for(
            WaitingReason.REVIEW,
            WaitingReason.CHECKS_RUNNING,
            WaitingReason.REVIEW,
            WaitingReason.ASSIGNEE,
        ),
    )
    assert ranking.awaiting_review_count == 2


@pytest.mark.parametrize(
    ("limit", "is_exceeded"),
    [(1, True), (2, False), (3, False)],
    ids=["below the count", "equal to the count", "above the count"],
)
def test_the_limit_is_exceeded_once_more_wait_than_it_allows(
    recommendations: Recommendations, limit: int, is_exceeded: bool
):
    """
    Two pull requests wait for review.
    """
    ranking = dataclasses.replace(
        recommendations,
        waiting=waiting_for(WaitingReason.REVIEW, WaitingReason.REVIEW),
        awaiting_review_limit=limit,
    )
    assert ranking.is_over_awaiting_review_limit is is_exceeded


@pytest.mark.parametrize(
    "check_state", [CombinedCheckState.SUCCESS, CombinedCheckState.NOT_REPORTED]
)
def test_a_pull_request_under_review_upstream_counts_against_the_limit(
    hub_site: HubSite,
    pull_request_source: RecordedPullRequestSource,
    tmp_path: Path,
    check_state: CombinedCheckState,
):
    """
    A maintenance pass linked the open item's pull request to its upstream one, so it is
    no task but the one pull request waiting for a review, where the policy allows none.
    """
    linked = PullRequestDescription(text="Prose.").add_upstream_link(
        link=UpstreamPullRequestLink(
            repository=Repository(owner="an-upstream-owner", name="a-project"), number=7
        )
    )
    pull_request_source.records[OPEN_PULL_REQUEST] = dataclasses.replace(
        PullRequestRecord.from_api(
            api_record={
                **api_pull_request(OPEN_PULL_REQUEST),
                PullRequestField.BODY.key: linked,
                PullRequestField.REQUESTED_REVIEWERS.key: [],
            }
        ),
        check_state=check_state,
        unresolved_review_thread_count=0,
        merges_into_default_branch=True,
    )

    hub_site.build(output=tmp_path / "site")
    ranking = dataclasses.replace(
        published_recommendations(tmp_path / "site"), awaiting_review_limit=0
    )

    assert OPEN_ITEM.title not in [task.title for task in ranking.tasks]
    assert ranking.awaiting_review_count == 1
    assert ranking.is_over_awaiting_review_limit


# %% the ranked list by kind


def test_the_tasks_are_grouped_by_kind_in_rank_order(
    recommendations: Recommendations,
):
    """
    A bug, a task of no kind, another bug and a feature: each kind is listed where its
    first task ranks, holding its tasks in rank order.
    """
    first, second = recommendations.tasks
    bug, no_kind, other_bug, feature = (
        dataclasses.replace(first, kind=WorkKind.BUG),
        dataclasses.replace(second, kind=None),
        dataclasses.replace(second, title="another bug", kind=WorkKind.BUG),
        dataclasses.replace(first, title="a feature", kind=WorkKind.FEATURE),
    )
    ranking = dataclasses.replace(
        recommendations, tasks=(bug, no_kind, other_bug, feature)
    )
    assert list(ranking.tasks_by_kind.items()) == [
        (WorkKind.BUG, (bug, other_bug)),
        (None, (no_kind,)),
        (WorkKind.FEATURE, (feature,)),
    ]


def test_only_tasks_with_a_finding_are_listed_to_fix(recommendations: Recommendations):
    """
    The issue has no finding; the open item names no kind.
    """
    assert recommendations.tasks_to_fix == (recommendations.tasks[1],)


# %% the hub page


def test_the_hub_shows_every_task_with_why_it_is_actionable_and_its_command(
    built_site: Path, recommendations: Recommendations
):
    """
    Each task's title, why the owner can act on it and its command are on the hub.
    """
    page = TextFile(path=built_site / SiteFile.PAGE).read()
    expected = [
        text
        for task in recommendations.tasks
        for text in (task.title, task.actionable_because, task.command)
        if text is not None
    ]
    assert [text for text in expected if html.escape(text) not in page] == []


def test_a_pull_request_to_open_upstream_offers_the_cards_contribute_button(
    tmp_path: Path, pull_request_source: RecordedPullRequestSource
):
    """
    A ready pull request in a fork is taken up by the button its item's card opens the
    upstream's form with, not by a command.
    """
    pull_request_source.fork_lineages[PLAN_REPOSITORY] = ForkLineage(
        upstream_repository=Repository(owner="an-upstream-owner", name="a-project"),
        upstream_default_branch="main",
        fork_default_branch="main",
    )
    pull_request_source.upstream_listings[PLAN_REPOSITORY] = {}
    pull_request_source.records[OPEN_PULL_REQUEST] = PullRequestRecord(
        state=RestPullRequestState.OPEN,
        base="main",
        merges_into_default_branch=True,
        check_state=CombinedCheckState.SUCCESS,
        requested_reviewers=[],
    )
    site = hub_site_over(
        publish_registry(tmp_path / "remotes", dataset_plans()), pull_request_source
    )
    site.build(output=tmp_path / "site")

    [task] = [
        task
        for task in published_recommendations(tmp_path / "site").tasks
        if task.title == OPEN_ITEM.title
    ]
    plan = site.built_repositories[NOTES_REPOSITORY].published_plans[SitePlan.FIRST]
    button = plan.page.cards_by_identifier[OPEN_ITEM.identifier].promotion
    assert (str(task.contribution_url), task.action_label, task.command) == (
        button.url,
        button.label,
        None,
    )
    page = TextFile(path=tmp_path / "site" / SiteFile.PAGE).read()
    assert f'href="{html.escape(button.url)}"' in page


@pytest.mark.parametrize(("freed_item_count", "is_shown"), [(1, True), (0, False)])
def test_the_hub_shows_how_many_items_can_start_once_a_task_lands(
    built: SiteSummary,
    recommendations: Recommendations,
    freed_item_count: int,
    is_shown: bool,
):
    """
    Two items wait on the task; a task that frees none of them shows no number.
    """
    with_waiting_items = dataclasses.replace(
        recommendations,
        tasks=(
            dataclasses.replace(
                recommendations.tasks[1],
                leverage=2,
                freed_item_count=freed_item_count,
            ),
        ),
    )
    page = HubPage(
        site=built,
        site_assets=SampleSiteAssets.SAMPLE_SITE.value,
        ranking_panel=RankingPanel(
            recommendations=with_waiting_items, file_url=RANKING_FILE_URL
        ),
    ).render()
    assert ">committed items waiting on it: 2<" in page
    assert (f">can start once this lands: {freed_item_count}<" in page) == is_shown


def test_the_hub_lists_the_waiting_work_with_what_it_waits_on(built_site: Path):
    """
    The assigned issue is linked beside its reason.
    """
    page = TextFile(path=built_site / SiteFile.PAGE).read()
    assert f'href="{ASSIGNED_ISSUE.url}"' in page
    assert WaitingReason.ASSIGNEE.value in page


def test_the_hub_lists_an_item_held_by_a_blocker_apart_from_what_waits_on_others(
    built: SiteSummary, recommendations: Recommendations
):
    """
    The blocker can be the owner's own decision, so it waits on no one else.
    """
    on_someone, held = waiting_for(WaitingReason.ASSIGNEE, WaitingReason.BLOCKER)
    held = dataclasses.replace(held, blockers=("Which of the two layouts to keep.",))
    ranking = dataclasses.replace(recommendations, waiting=(on_someone, held))

    page = HubPage(
        site=built,
        site_assets=SampleSiteAssets.SAMPLE_SITE.value,
        ranking_panel=RankingPanel(recommendations=ranking, file_url=RANKING_FILE_URL),
    ).render()

    assert ranking.held_by_blocker == (held,)
    assert ranking.waiting_on_others == (on_someone,)
    held_section = page.partition("<h2>Held by a blocker</h2>")[2]
    assert held.blockers[0] in held_section.partition("</section>")[0]


def test_the_hub_shows_a_finding_with_how_to_fix_it(
    built: SiteSummary, recommendations: Recommendations
):
    """
    Both what is wrong and its correction are on the hub.
    """
    finding = RankingFinding(
        message="the item has an unknown focus", correction="declare it"
    )
    with_finding = dataclasses.replace(
        recommendations,
        tasks=(dataclasses.replace(recommendations.tasks[1], findings=(finding,)),),
    )
    page = HubPage(
        site=built,
        site_assets=SampleSiteAssets.SAMPLE_SITE.value,
        ranking_panel=RankingPanel(
            recommendations=with_finding, file_url=RANKING_FILE_URL
        ),
    ).render()
    assert finding.message in page
    assert finding.correction in page


def test_the_hub_reads_the_ranking_from_its_file_on_the_site(
    hub_site: HubSite, built_site: Path
):
    """
    The page's script fetches the file the build wrote beside it.
    """
    page = TextFile(path=built_site / SiteFile.PAGE).read()
    assert json.dumps(hub_site.recommendations_url) in page


def test_the_ranking_has_no_page_of_its_own(built_site: Path):
    """
    The hub holds the ranking; only its file is written beside the hub.
    """
    assert not (built_site / "recommendations.html").exists()


def test_the_phone_widgets_file_is_composed_of_the_published_ranking(
    hub_site: HubSite, built_site: Path, recommendations: Recommendations
):
    """
    Both files are written from one ranking, so they agree.
    """
    written = json.loads(TextFile(path=built_site / SiteFile.PHONE_WIDGET).read())
    composer = PhoneWidgetComposer(address=hub_site.address)
    assert written == composer.compose(recommendations=recommendations).to_json()


def test_builds_at_different_times_of_the_same_ranking_have_the_same_digest(
    hub_site: HubSite, tmp_path: Path
):
    """
    Only the build time differs, so a deploy is skipped.
    """
    later = dataclasses.replace(hub_site, built_at=datetime(2030, 1, 1, tzinfo=UTC))

    hub_site.build(output=tmp_path / "first")
    later.build(output=tmp_path / "second")

    assert (
        SiteDigest(site_directory=tmp_path / "first").value
        == SiteDigest(site_directory=tmp_path / "second").value
    )


def test_a_build_ranking_by_the_default_policy_says_so(
    hub_site: HubSite, registry_remotes: Path, tmp_path: Path
):
    """
    The file and the hub both say that the default ranks and how to replace it.
    """
    output = tmp_path / "site-ranked-by-default"
    HubSite(
        address=hub_site.address,
        pull_request_source=hub_site.pull_request_source,
        hub=hub_site.hub,
        publication_scope=EveryRepository(),
        remote_root=str(registry_remotes),
        priority_policy=DefaultPriorityPolicy.read_shipped(),
    ).build(output=output)
    notice = DefaultPriorityPolicy.default_policy_notice
    assert published_recommendations(output).default_policy_notice == notice
    page = TextFile(path=output / SiteFile.PAGE).read()
    assert notice in html.unescape(page)


def test_a_build_by_the_owners_policy_shows_no_notice_of_the_default(
    built_site: Path, recommendations: Recommendations
):
    """
    The registry's notes hold a policy of their own.
    """
    assert recommendations.default_policy_notice is None
    page = TextFile(path=built_site / SiteFile.PAGE).read()
    assert DefaultPriorityPolicy.default_policy_notice not in html.unescape(page)


# %% the local site and private repositories


def test_the_local_selection_reads_the_registrys_policy(registry_remotes: Path):
    """
    The policy is the one the registry's notes hold.
    """
    selection = RepositorySelection(
        registry=NOTES_REPOSITORY, remote_root=str(registry_remotes)
    )
    assert selection.priority_policy() == PriorityPolicy.from_yaml(text=POLICY_TEXT)


def test_a_local_selection_without_a_registry_ranks_by_the_default_policy():
    """
    Without a registry there are no notes to read a policy from.
    """
    assert RepositorySelection().priority_policy() == (
        DefaultPriorityPolicy.read_shipped()
    )


@pytest.fixture
def private_registry_remotes(tmp_path: Path) -> Path:
    """
    A directory standing in for GitHub, where the registry's hub file lists the notes
    repository and a private one whose one plan has an item ready to start.
    """
    remote_root = publish_registry(
        tmp_path / "remotes",
        dataset_plans(),
        listed=(NOTES_REPOSITORY, SiteRepository.PRIVATE.value),
    )
    private_plans = DatasetLocation.SITE_PRIVATE_PLANS.value
    publish_notes(
        remote_root,
        SiteRepository.PRIVATE.value,
        {
            path.relative_to(private_plans): TextFile(path=path).read()
            for path in private_plans.rglob("*")
            if path.is_file()
        },
    )
    return remote_root


def test_the_local_site_ranks_the_work_of_private_repositories(
    private_registry_remotes: Path, tmp_path: Path
):
    """
    The local build reads the registry's policy and ranks the private plan's item. Only
    the owner reads it, so it holds the policy's rules too.
    """
    output = tmp_path / "site"
    selection = RepositorySelection(
        registry=NOTES_REPOSITORY,
        narrowed_to=(NOTES_REPOSITORY, SiteRepository.PRIVATE.value),
        remote_root=str(private_registry_remotes),
    )
    LocalSiteBuild(
        selection=selection,
        address=SiteAddress(site_url=SiteSampleText.SITE_URL.value),
        pull_request_source=RecordedPullRequestSource(),
    ).build(output=output)
    ranking = published_recommendations(output)
    assert PRIVATE_ITEM_TITLE in [task.title for task in ranking.tasks]
    assert ranking.refill.rules == DayFillingRules.from_policy(
        policy=selection.priority_policy()
    )


@pytest.mark.parametrize("file", [SiteFile.RECOMMENDATIONS, SiteFile.PHONE_WIDGET])
def test_the_public_site_never_ranks_the_work_of_a_private_repository(
    file: Path,
    private_registry_remotes: Path,
    pull_request_source: RecordedPullRequestSource,
    tmp_path: Path,
):
    """
    The private repository is not published, so its item's title is nowhere in the
    ranking, nor in what a phone's widget shows of it.
    """
    site = dataclasses.replace(
        hub_site_over(private_registry_remotes, pull_request_source),
        publication_scope=PublicRepositoriesOnly(
            github=visibility_client(
                public=[NOTES_REPOSITORY], private=[SiteRepository.PRIVATE.value]
            )
        ),
    )
    site.build(output=tmp_path / "site")
    published = TextFile(path=tmp_path / "site" / file).read()
    assert PRIVATE_ITEM_TITLE not in published


PAGE_FITS_ITS_WIDTH = Path(__file__).with_name("page_fits_its_width.js")
"""
The script saying whether the page is no wider than the browser's window.
"""

PHONE_VIEWPORT = {"width": 390, "height": 844}
"""
The size of a phone's screen held upright, in CSS pixels.
"""


# %% the hub in the browser


@dataclass(kw_only=True)
class ServedSite:
    """
    The built site served at its address, its ranking's file answered as a test sets it,
    every other address refused.
    """

    page: Page
    """
    The browser page the site is opened in.
    """

    site_directory: Path
    """
    The directory the site was built into.
    """

    rankings: list[Recommendations] = field(default_factory=list)
    """
    What the ranking's file answers, one read each, the last for every later read; the
    built file while empty.
    """

    posts: list[str] = field(default_factory=list)
    """
    Every address the page posted to, in order.
    """

    def __post_init__(self) -> None:
        self.page.route("**/*", lambda route: self.answer(route=route))

    def answer(self, *, route: Route) -> None:
        """
        Answer one request the page makes.
        """
        url = route.request.url.split("?")[0].split("#")[0]
        if not url.startswith(SiteSampleText.SITE_URL):
            route.abort()
            return
        if route.request.method == HTTPMethod.POST:
            self.posts.append(url)
            route.fulfill(status=HTTPStatus.OK, body="")
            return
        relative = url.removeprefix(SiteSampleText.SITE_URL)
        if relative == SiteFile.RECOMMENDATIONS.as_posix() and self.rankings:
            ranking = (
                self.rankings.pop(0) if len(self.rankings) > 1 else self.rankings[0]
            )
            route.fulfill(
                content_type="application/json", body=json.dumps(ranking.to_json())
            )
            return
        path = self.site_directory / (relative or SiteFile.PAGE)
        if path.is_dir():
            path = path / SiteFile.PAGE
        if not path.is_file():
            route.fulfill(status=HTTPStatus.NOT_FOUND, body="")
            return
        content_type, _ = mimetypes.guess_type(path.name)
        route.fulfill(content_type=content_type, body=path.read_bytes())

    def open_page(self, *, fragment: str = "") -> None:
        """
        Open the hub, with *fragment* as its address's fragment.
        """
        self.page.goto(f"{SiteSampleText.SITE_URL}{fragment}")


def write_hub(site_directory: Path, summary: SiteSummary, panel: RankingPanel) -> None:
    """
    Write the hub page showing *panel* over the built site's own hub.
    """
    TextFile(path=site_directory / SiteFile.PAGE).write(
        text=HubPage(
            site=summary,
            site_assets=SampleSiteAssets.SAMPLE_SITE.value,
            ranking_panel=panel,
        ).render()
    )


def later(ranking: Recommendations) -> Recommendations:
    """
    :return: *ranking* as a build an hour later published it.
    """
    return dataclasses.replace(ranking, built_at=ranking.built_at + timedelta(hours=1))


def ranking_status(page: Page) -> Locator:
    """
    :return: The text saying whether a newer ranking is ready or awaited.
    """
    return page.locator(f"[{RankingPanelAttribute.STATUS}]")


@pytest.fixture
def served(browser_page: Page, built_site: Path) -> ServedSite:
    """
    The built site served at its address.
    """
    return ServedSite(page=browser_page, site_directory=built_site)


# %% the day's tasks


def test_the_hub_leads_with_the_task_to_do_now(
    served: ServedSite, recommendations: Recommendations
):
    """
    The day's first task is the card under "Do this now".
    """
    served.open_page()
    expect(served.page.locator(".do-now h3:visible")).to_have_text(
        recommendations.diverse_day.tasks[0].title
    )


def another_day_than_the_first(recommendations: Recommendations) -> DayQueue:
    """
    :return: The first published day whose first task differs from the diverse day's.
    """
    return next(
        day
        for day in recommendations.day_queues
        if day.tasks and day.tasks[0] != recommendations.diverse_day.tasks[0]
    )


def choose_day(served: ServedSite, day: DayQueue) -> None:
    """
    Choose *day* in the hub's choice of day.
    """
    served.page.locator(f"[{RankingPanelAttribute.DAY_CHOICE}]").select_option(
        day.identifier
    )


def test_choosing_another_day_shows_its_queue_at_once(
    served: ServedSite, recommendations: Recommendations
):
    """
    Choosing another day shows its queue at once.
    """
    day = another_day_than_the_first(recommendations)
    served.open_page()
    choose_day(served, day)
    expect(served.page.locator(".do-now h3:visible")).to_have_text(day.tasks[0].title)


def test_why_a_pull_requests_task_is_actionable_links_its_pull_request(
    served: ServedSite, recommendations: Recommendations
):
    """
    The reason naming the pull request opens it.
    """
    [task] = [task for task in recommendations.tasks if task.pull_request_url]
    served.open_page()
    expect(
        served.page.locator(f'a[href="{task.pull_request_url}"]:visible').first
    ).to_have_text(task.actionable_because)


def test_the_chosen_day_is_kept_when_the_hub_is_opened_again(
    served: ServedSite, recommendations: Recommendations
):
    """
    The chosen day is kept when the hub is opened again.
    """
    day = another_day_than_the_first(recommendations)
    served.open_page()
    choose_day(served, day)
    served.page.reload()
    expect(served.page.locator(f"[{RankingPanelAttribute.DAY_CHOICE}]")).to_have_value(
        day.identifier
    )
    expect(served.page.locator(".do-now h3:visible")).to_have_text(day.tasks[0].title)


def test_a_tasks_action_button_copies_its_command(
    served: ServedSite, recommendations: Recommendations
):
    """
    The open item's pull request stage leads the day's queue; its action copies its
    command.
    """
    served.page.add_init_script(path=BrowserScript.CLIPBOARD_RECORDER)
    served.open_page()
    served.page.locator(".do-now .task-actions .action-button:visible").click()
    assert served.page.evaluate("window.copiedTexts") == [
        recommendations.diverse_day.tasks[0].command
    ]


def test_new_work_asks_to_finish_or_park_one_first_over_the_limit(
    served: ServedSite,
    built: SiteSummary,
    built_site: Path,
    recommendations: Recommendations,
):
    """
    One pull request waits for review where the limit allows none: the issue, which
    starts new work, cannot be taken up; the open item's pull request still can.
    """
    over_limit = dataclasses.replace(
        recommendations,
        waiting=waiting_for(WaitingReason.REVIEW),
        awaiting_review_limit=0,
    )
    write_hub(
        built_site,
        built,
        RankingPanel(recommendations=over_limit, file_url=RANKING_FILE_URL),
    )
    served.open_page()
    buttons = served.page.locator(
        f"[{RankingPanelAttribute.TAB_PANEL}='{HubTab.RECOMMENDED}'] "
        ".recommended-task .task-actions .action-button"
    )
    expect(buttons).to_have_text(
        [
            "Finish or park one first"
            if task.starts_new_work
            else f"▸ {task.action_label}"
            for task in over_limit.tasks
        ]
    )


# %% the Recommended tab


def test_the_recommended_tab_lists_the_tasks_by_kind(
    served: ServedSite, recommendations: Recommendations
):
    """
    Choosing the tab shows a heading per kind, in the order the kinds first rank.
    """
    served.open_page()
    served.page.locator(f"[{RankingPanelAttribute.TAB}='{HubTab.RECOMMENDED}']").click()
    panel = served.page.locator(
        f"[{RankingPanelAttribute.TAB_PANEL}='{HubTab.RECOMMENDED}']"
    )
    expect(panel).to_be_visible()
    expect(panel.locator(".recommendations h2")).to_contain_text(
        [kind or "No kind" for kind in recommendations.tasks_by_kind]
    )


def test_the_tasks_to_fix_fold_into_one_line_above_the_ranked_list(
    served: ServedSite, recommendations: Recommendations
):
    """
    However many tasks carry a finding, the list of them starts folded, naming how many.
    """
    served.open_page(fragment=f"#{HubTab.RECOMMENDED}")
    tasks_to_fix = served.page.locator(".tasks-to-fix")
    expect(tasks_to_fix).not_to_have_attribute("open", "")
    expect(tasks_to_fix.locator("summary")).to_have_text(
        f"Fix these so they rank well: {len(recommendations.tasks_to_fix)}"
    )
    expect(tasks_to_fix.locator("li").first).to_be_hidden()


def test_an_address_naming_the_recommended_tab_opens_it(served: ServedSite):
    """
    The repositories are hidden behind it.
    """
    served.open_page(fragment=f"#{HubTab.RECOMMENDED}")
    expect(
        served.page.locator(
            f"[{RankingPanelAttribute.TAB_PANEL}='{HubTab.RECOMMENDED}']"
        )
    ).to_be_visible()
    expect(
        served.page.locator(
            f"[{RankingPanelAttribute.TAB_PANEL}='{HubTab.REPOSITORIES}']"
        )
    ).to_be_hidden()


# %% keeping the ranking current


def test_a_newer_ranking_than_the_page_shows_is_offered(
    served: ServedSite, recommendations: Recommendations
):
    """
    The file names a later build than the page, so the page links its newer self.
    """
    newer = later(recommendations)
    served.rankings = [newer]
    served.open_page()
    link = ranking_status(served.page).locator("a")
    expect(link).to_be_visible()
    query = parse_qs(urlsplit(link.get_attribute("href")).query)
    [built_at] = query[RankingAddressParameter.BUILT_AT]
    assert datetime.fromisoformat(built_at) == newer.built_at


def test_the_ranking_the_page_shows_offers_nothing_newer(
    served: ServedSite, recommendations: Recommendations
):
    """
    The file holds the ranking the page was built with.
    """
    served.rankings = [recommendations]
    served.open_page()
    served.page.wait_for_load_state("networkidle")
    expect(ranking_status(served.page)).to_have_text("")


def test_refresh_waits_for_a_newer_ranking_then_shows_it(
    served: ServedSite,
    built: SiteSummary,
    built_site: Path,
    recommendations: Recommendations,
):
    """
    The file holds the same ranking for three reads, then a newer one.
    """
    write_hub(
        built_site,
        built,
        RankingPanel(
            recommendations=recommendations,
            file_url=RANKING_FILE_URL,
            recheck_after_period=timedelta(milliseconds=50),
        ),
    )
    served.rankings = [recommendations] * 4 + [later(recommendations)]
    served.open_page()
    served.page.locator(f"[{RankingPanelAttribute.REFRESH}]").click()
    served.page.wait_for_url(f"**?{RankingAddressParameter.BUILT_AT}=*")


def test_refresh_says_when_no_newer_ranking_came(
    served: ServedSite,
    built: SiteSummary,
    built_site: Path,
    recommendations: Recommendations,
):
    """
    The file keeps the ranking the page shows past the longest wait.
    """
    panel = RankingPanel(
        recommendations=recommendations,
        file_url=RANKING_FILE_URL,
        recheck_after_period=timedelta(milliseconds=50),
        longest_wait_time=timedelta(milliseconds=300),
    )
    write_hub(built_site, built, panel)
    served.rankings = [recommendations]
    served.open_page()
    served.page.locator(f"[{RankingPanelAttribute.REFRESH}]").click()
    expect(ranking_status(served.page)).to_have_text(
        "No newer ranking was built in"
        f" {panel.longest_wait_time.total_seconds() / 60:g} minutes."
    )


def test_refresh_on_the_local_site_asks_its_server_to_build_anew(
    served: ServedSite, built_site: Path, recommendations: Recommendations
):
    """
    The hub carries the build status the local server puts on every page.
    """
    hub = built_site / SiteFile.PAGE
    build_status = TemplatePage.render_named_template(
        template_name=SiteTemplate.LOCAL_BUILD_STATUS.name,
        built_at=None,
        failure=None,
        rebuilding=False,
        release_notice=None,
        local_build_attribute=LocalBuildAttribute,
    )
    TextFile(path=hub).write(
        text=BuiltPage(markup=TextFile(path=hub).read()).add_build_status(
            build_status=build_status
        )
    )
    served.rankings = [recommendations]
    served.open_page()
    with served.page.expect_response(
        lambda response: response.request.method == HTTPMethod.POST
    ):
        served.page.locator(f"[{RankingPanelAttribute.REFRESH}]").click()
    expect(ranking_status(served.page)).to_have_text("Waiting for a newer ranking…")
    assert served.posts == [SiteSampleText.SITE_URL]


# %% phone width


def test_the_day_comes_first_and_nothing_overflows_at_phone_width(
    served: ServedSite,
):
    """
    The day's tasks stack above the tabs, and the page is no wider than the screen.
    """
    served.page.set_viewport_size(PHONE_VIEWPORT)
    served.open_page()
    today = served.page.locator(".today").bounding_box()
    tabs = served.page.locator(".hub-tabs").bounding_box()
    assert today["y"] + today["height"] <= tabs["y"]
    assert served.page.evaluate(TextFile(path=PAGE_FITS_ITS_WIDTH).read())
