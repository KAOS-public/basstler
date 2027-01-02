"""
Tests that the public site build never publishes a repository not known to be public,
while the local build publishes it in full.
"""

from __future__ import annotations

import html
import json
from collections.abc import Callable
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path

import pytest

from basstler.github.pull_request_source import GitHubPullRequestSource
from basstler.github.repository import Repository
from basstler.plan.structure import Plan
from basstler.plan_site.__main__ import HubSite, PlanSource, SiteFile
from basstler.plan_site.exceptions import MalformedHubEntryError
from basstler.plan_site.hub import PlanHub, SiteAddress
from basstler.plan_site.hub_page import SiteSummary
from basstler.plan_site.item_classifier import ItemClassifier
from basstler.plan_site.publication_scope import (
    EveryRepository,
    PublicationScope,
    PublicRepositoriesOnly,
)
from basstler.plan_site.recommendations import Recommendations
from basstler.recommender.priority_policy import DefaultPriorityPolicy
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.constants.site import SiteRepository, SiteSampleText
from basstler_testing.github.pull_request_api import refusal
from basstler_testing.github.visibility_client import visibility_client
from basstler_testing.plan.first_plan import (
    ELSEWHERE_PULL_REQUEST,
    FIRST_PLAN,
    PLAN_REPOSITORY,
    client_refused_the_other_repository,
)
from basstler_testing.recorded_pull_requests import RecordedPullRequestSource
from .test_hub import publish_notes

# %% a hub listing a public and a private repository


@pytest.fixture
def private_plan() -> Plan:
    """
    The one plan the private repository's notes hold.
    """
    [source] = PlanSource.every_plan_in(
        plans_directory=DatasetLocation.SITE_PRIVATE_PLANS.value
    )
    return Plan.from_mapping(data=source.manifest)


@pytest.fixture
def remotes(tmp_path: Path) -> Path:
    """
    A directory standing in for GitHub: the public notes repository carries the
    dataset's plans, the private one :func:`private_plan`.
    """
    remote_root = tmp_path / "remotes"
    for repository, plans_directory in (
        (SiteRepository.NOTES.value, DatasetLocation.SITE_PLANS.value),
        (SiteRepository.PRIVATE.value, DatasetLocation.SITE_PRIVATE_PLANS.value),
    ):
        publish_notes(
            remote_root,
            repository,
            {
                path.relative_to(plans_directory): path.read_text(encoding="utf-8")
                for path in plans_directory.rglob("*")
                if path.is_file()
            },
        )
    return remote_root


def build(scope: PublicationScope, remotes: Path, output: Path) -> SiteSummary:
    """
    :param scope: Which listed repositories the build may publish.
    :param remotes: Where the listed repositories are fetched from.
    :param output: The directory to write the site into.
    :return: The site's summary.
    """
    listed = (SiteRepository.NOTES.value, SiteRepository.PRIVATE.value)
    return HubSite(
        address=SiteAddress(site_url=SiteSampleText.SITE_URL),
        pull_request_source=RecordedPullRequestSource(),
        hub=PlanHub(
            registry=str(SiteRepository.NOTES.value),
            repositories=[str(repository) for repository in listed],
        ),
        publication_scope=scope,
        remote_root=str(remotes),
        priority_policy=DefaultPriorityPolicy.read_shipped(),
    ).build(output=output)


def files_holding(text: str, site: Path) -> list[Path]:
    """
    :param text: The text to look for.
    :param site: The built site.
    :return: Every built file holding it, the site digest included.
    """
    return [
        path.relative_to(site)
        for path in site.rglob("*")
        if path.is_file() and text.encode() in path.read_bytes()
    ]


PUBLIC_ONLY = PublicRepositoriesOnly(
    github=visibility_client(
        public=[SiteRepository.NOTES.value], private=[SiteRepository.PRIVATE.value]
    )
)
"""
The public build's scope, over GitHub saying the notes repository is public and the
other private.
"""

VISIBILITY_UNKNOWN = PublicRepositoriesOnly(
    github=visibility_client(public=[SiteRepository.NOTES.value])
)
"""
The public build's scope, over GitHub refusing to describe the private repository.
"""


# %% a listed entry that names no repository


def test_an_entry_that_names_no_repository_ends_the_build(
    remotes: Path, tmp_path: Path
):
    """
    A site without that repository's plans would look complete.
    """
    site = HubSite(
        address=SiteAddress(site_url=SiteSampleText.SITE_URL),
        pull_request_source=RecordedPullRequestSource(),
        hub=PlanHub(
            registry=str(SiteRepository.NOTES.value),
            repositories=[str(SiteRepository.NOTES.value), "oops"],
        ),
        publication_scope=PUBLIC_ONLY,
        remote_root=str(remotes),
        priority_policy=DefaultPriorityPolicy.read_shipped(),
    )

    with pytest.raises(MalformedHubEntryError):
        site.build(output=tmp_path / "site")


# %% the public build


@pytest.mark.parametrize("scope", [PUBLIC_ONLY, VISIBILITY_UNKNOWN])
def test_the_public_build_writes_a_private_plan_into_no_file(
    scope: PublicationScope, private_plan: Plan, remotes: Path, tmp_path: Path
):
    """
    The public build writes a private plan into no file.
    """
    site = tmp_path / "site"
    build(scope, remotes, site)
    assert files_holding(private_plan.title, site) == []
    assert not (site / str(SiteRepository.PRIVATE.value)).exists()


@pytest.mark.parametrize("scope", [PUBLIC_ONLY, VISIBILITY_UNKNOWN])
def test_the_public_build_names_a_repository_not_known_to_be_public_nowhere(
    scope: PublicationScope,
    remotes: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture,
):
    """
    Neither a built file nor the build's log, which is public too, holds its name.
    """
    private_name = str(SiteRepository.PRIVATE.value)
    site = tmp_path / "site"
    build(EveryRepository(), remotes, tmp_path / "local-site")
    assert Path(SiteFile.PAGE) in files_holding(private_name, tmp_path / "local-site")
    capsys.readouterr()

    summary = build(scope, remotes, site)

    log = capsys.readouterr()
    assert [repository.name for repository in summary.repositories] == [
        str(SiteRepository.NOTES.value)
    ]
    assert files_holding(private_name, site) == []
    assert private_name not in log.out + log.err


@pytest.mark.parametrize(
    ("scope", "number_of_unnamed_repositories"),
    [(PUBLIC_ONLY, 0), (VISIBILITY_UNKNOWN, 1)],
)
def test_the_public_build_counts_the_repositories_whose_visibility_was_not_read(
    scope: PublicationScope,
    number_of_unnamed_repositories: int,
    remotes: Path,
    tmp_path: Path,
):
    """
    One GitHub says is private is left out on purpose, so it is not counted.
    """
    summary = build(scope, remotes, tmp_path / "site")

    assert summary.number_of_unnamed_repositories == number_of_unnamed_repositories


def test_the_hub_and_the_log_say_how_many_repositories_could_not_be_read(
    remotes: Path, tmp_path: Path, capsys: pytest.CaptureFixture
):
    """
    A public repository GitHub did not answer for is missed there.
    """
    site = tmp_path / "site"
    everything_read = build(PUBLIC_ONLY, remotes, site)
    assert everything_read.unnamed_repositories_notice is None
    capsys.readouterr()

    notice = build(VISIBILITY_UNKNOWN, remotes, site).unnamed_repositories_notice

    assert Path(SiteFile.PAGE) in files_holding(notice, site)
    assert notice in capsys.readouterr().err.splitlines()


def test_the_public_build_counts_only_the_public_repository(
    remotes: Path, tmp_path: Path
):
    """
    The public build counts only the public repository.
    """
    summary = build(PUBLIC_ONLY, remotes, tmp_path / "site")
    [public] = summary.repositories
    assert summary.total == public.total


def test_the_public_build_publishes_a_public_repository(remotes: Path, tmp_path: Path):
    """
    The public build publishes a public repository.
    """
    summary = build(PUBLIC_ONLY, remotes, tmp_path / "site")
    assert summary.repositories[0].left_out_reason is None


# %% a repository only a public plan names


@dataclass(kw_only=True)
class PublishedBuild:
    """
    What a build of the public notes published, its log included.
    """

    site: Path
    """
    The directory it wrote.
    """

    summary: SiteSummary
    """
    Its summary.
    """

    log: str
    """
    What it logged.
    """

    @property
    def unread_repositories(self) -> list[Repository]:
        """
        The repositories its day list says were not read.
        """
        ranking = json.loads(TextFile(path=self.site / SiteFile.RECOMMENDATIONS).read())
        origin = Recommendations.from_json(data=ranking).origin
        return [work.repository for work in origin.unread]

    @property
    def naming_page(self) -> str:
        """
        The page of the plan naming the repository.
        """
        plan = Path(str(SiteRepository.NOTES.value), FIRST_PLAN.id)
        return html.unescape(TextFile(path=self.site / plan / SiteFile.PAGE).read())


@pytest.fixture
def access_warning() -> str:
    """
    What the first plan's item in another repository shows where that one may be named
    and cannot be read.
    """
    repository = ELSEWHERE_PULL_REQUEST.repository
    return ItemClassifier.access_warning_of(
        repository=repository, refusal=refusal(repository, HTTPStatus.NOT_FOUND)
    )


@pytest.fixture
def build_naming(
    remotes: Path, tmp_path: Path, capsys: pytest.CaptureFixture
) -> Callable[[PublicationScope], PublishedBuild]:
    """
    Builds the public notes alone in a scope, reading the pull requests of every
    repository but the one only an item of the first plan names.
    """
    notes = SiteRepository.NOTES.value

    def build_in(scope: PublicationScope) -> PublishedBuild:
        """
        :param scope: Which repositories the build may publish.
        :return: What it published.
        """
        summary = HubSite(
            address=SiteAddress(site_url=SiteSampleText.SITE_URL),
            pull_request_source=GitHubPullRequestSource(
                client=client_refused_the_other_repository()
            ),
            hub=PlanHub(registry=str(notes), repositories=[str(notes)]),
            publication_scope=scope,
            remote_root=str(remotes),
            priority_policy=DefaultPriorityPolicy.read_shipped(),
        ).build(output=tmp_path / "site")
        return PublishedBuild(
            site=tmp_path / "site", summary=summary, log=capsys.readouterr().err
        )

    return build_in


@pytest.mark.parametrize(
    "scope",
    [
        EveryRepository(),
        PublicRepositoriesOnly(
            github=visibility_client(
                public=[
                    SiteRepository.NOTES.value,
                    PLAN_REPOSITORY,
                    ELSEWHERE_PULL_REQUEST.repository,
                ]
            )
        ),
    ],
    ids=["local", "public"],
)
def test_a_repository_that_may_be_named_is_said_not_to_be_read(
    scope: PublicationScope,
    build_naming: Callable[[PublicationScope], PublishedBuild],
    access_warning: str,
):
    """
    Its pull requests are missed by name: on its item, in the day list and in the log.
    """
    built = build_naming(scope)

    assert ELSEWHERE_PULL_REQUEST.repository in built.unread_repositories
    assert access_warning in built.naming_page
    assert access_warning in built.log
    assert built.summary.number_of_unnamed_repositories == 0


@pytest.mark.parametrize(
    "private",
    [[ELSEWHERE_PULL_REQUEST.repository], []],
    ids=["private", "of unknown visibility"],
)
def test_a_repository_not_known_to_be_public_is_only_counted_as_not_read(
    private: list[Repository],
    build_naming: Callable[[PublicationScope], PublishedBuild],
    access_warning: str,
):
    """
    The plan's own link keeps naming it; the day list, the log and the warning on its
    item, which basstler writes, do not.
    """
    built = build_naming(
        PublicRepositoriesOnly(
            github=visibility_client(
                public=[SiteRepository.NOTES.value, PLAN_REPOSITORY], private=private
            )
        )
    )

    assert ELSEWHERE_PULL_REQUEST.repository not in built.unread_repositories
    assert str(ELSEWHERE_PULL_REQUEST.repository) not in built.log
    assert access_warning not in built.naming_page
    assert str(ELSEWHERE_PULL_REQUEST.repository) in built.naming_page
    assert built.summary.number_of_unnamed_repositories == 1


# %% the local build


def test_the_local_build_publishes_a_private_plan(
    private_plan: Plan, remotes: Path, tmp_path: Path
):
    """
    The local build publishes a private plan.
    """
    site = tmp_path / "site"
    build(EveryRepository(), remotes, site)
    private_page = Path(str(SiteRepository.PRIVATE.value), private_plan.id)
    assert private_page / SiteFile.PAGE in files_holding(private_plan.title, site)
