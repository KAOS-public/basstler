"""
Tests for basstler.plan_site's static plan site: the hub, each repository's index, and
each plan's page.
"""

from __future__ import annotations

import dataclasses
import html
from datetime import UTC, datetime
from http import HTTPStatus
from pathlib import Path

import pytest

from basstler.environment import EnvironmentFlag, GitHubActionsVariable
from basstler.github.account import GitHubAccount
from basstler.github.exceptions import GitHubRequestFailed
from basstler.github.pull_request_record import (
    PullRequestField,
)
from basstler.github.client import GitHubRestClient
from basstler.github.pull_request_source import GitHubPullRequestSource
from basstler.github.pull_request_state import PullRequestRecord
from basstler.github.states import CombinedCheckState, RestPullRequestState
from basstler.plan.dependencies import DependencyReference, DependencyResolver
from basstler.plan.exceptions import PlanValidationError
from basstler.plan.model import ItemStatus, ManifestKey, PlanDocument, PlanManifest
from basstler.plan.repository_rules import RepositoryRules
from basstler.plan.structure import Plan
from basstler.plan.validation import PlanValidator
from basstler.plan_site.__main__ import (
    HubSite,
    PlanSource,
    RepositorySite,
    SiteDigest,
    SiteFile,
)
from basstler.plan_site.cards import LiveStateAttribute, PlanTimeAttribute
from basstler.plan_site.chip_tone import ChipTone
from basstler.plan.model_scale import ModelScale, ModelScaleSetting
from basstler.plan_site.hub import NotesBranch, PlanHub, SiteAddress
from basstler.plan_site.hub_page import PlanSummary, SiteStylesheet, SkippedPage
from basstler.plan_site.item_classifier import ItemClassifier
from basstler.plan_site.locations import SiteTemplate
from basstler.plan_site.publication_scope import EveryRepository
from basstler.locations import ProjectLocation
from basstler.shell_configuration import PersonalNotesSetting
from basstler.recommender.priority_policy import DefaultPriorityPolicy
from basstler.text_file import TextFile
from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.plan_site.notes_remote import publish_notes
from basstler_testing.constants.site import SitePlan, SiteRepository, SiteSampleText
from basstler_testing.github.pull_request_api import (
    api_pull_request,
    details_of,
    listing_path,
)
from basstler_testing.github.recorded_client import RecordedGitHubClient
from basstler_testing.plan.first_plan import (
    ELSEWHERE_PULL_REQUEST,
    FIRST_PLAN,
    MERGED_PULL_REQUEST,
    OPEN_PULL_REQUEST,
    PLAN_REPOSITORY,
)
from basstler_testing.recorded_pull_requests import RecordedPullRequestSource

NOTES_REPOSITORY = SiteRepository.NOTES.value
"""
The repository whose notes the dataset's plans stand in for.
"""

REPOSITORY_URL = f"{SiteSampleText.SITE_URL}{NOTES_REPOSITORY}/"
"""
Where that repository's index is served from.
"""

PUBLISHED_PLANS = (SitePlan.FIRST, SitePlan.SECOND)
"""
The dataset's plans whose manifests pass validation.
"""


def link_to(url: str) -> str:
    """
    :param url: The address a page links to.
    :return: The attribute a rendered link to it carries.
    """
    return f'href="{url}"'


def page_of(output: Path, plan: SitePlan | None = None) -> str:
    """
    :param output: The site's root directory.
    :param plan: The plan whose page to read, or ``None`` for the index.
    :return: The page the notes repository serves there.
    """
    directory = output / str(NOTES_REPOSITORY)
    if plan is not None:
        directory /= plan
    return (directory / SiteFile.PAGE).read_text(encoding="utf-8")


# %% the plans the notes branch carries


def test_every_plan_in_reads_only_directories_that_carry_a_manifest():
    """
    Every plan in reads only directories that carry a manifest.
    """
    sources = PlanSource.every_plan_in(plans_directory=DatasetLocation.SITE_PLANS.value)
    assert [source.directory_name for source in sources] == sorted(SitePlan)


def test_from_directory_reads_the_roadmap():
    """
    From directory reads the roadmap.
    """
    source = PlanSource.from_directory(directory=SitePlan.FIRST.directory)
    assert source.roadmap_text == (
        (SitePlan.FIRST.directory / PlanDocument.ROADMAP).read_text(encoding="utf-8")
    )


def test_from_directory_leaves_an_item_without_a_difficulty_without_one(
    tmp_path: Path,
):
    """
    Reading a plan fills in no difficulty for an item that was never judged.
    """
    manifest = PlanManifest.from_file(
        path=SitePlan.SECOND.directory / PlanDocument.MANIFEST
    )
    stripped = PlanManifest(
        content={
            **manifest.content,
            ManifestKey.ITEMS.key: [
                {
                    key: value
                    for key, value in item.content.items()
                    if key != ManifestKey.DIFFICULTY.key
                }
                for item in manifest.items
            ],
        }
    )
    stripped.write(path=tmp_path / PlanDocument.MANIFEST)

    source = PlanSource.from_directory(directory=tmp_path)

    assert source.manifest == stripped.content


def test_from_directory_without_a_roadmap_reads_it_as_empty(tmp_path: Path):
    """
    From directory without a roadmap reads it as empty.
    """
    manifest = SitePlan.SECOND.directory / PlanDocument.MANIFEST
    (tmp_path / PlanDocument.MANIFEST).write_text(
        manifest.read_text(encoding="utf-8"), encoding="utf-8"
    )
    assert PlanSource.from_directory(directory=tmp_path).roadmap_text == ""


# %% building the site


def test_build_writes_the_index_and_a_page_and_item_records_per_valid_plan(
    site: RepositorySite, tmp_path: Path
):
    """
    Each published plan gets its page and the item records its open page re-reads.
    """
    site.build(output=tmp_path)
    written = sorted(path for path in tmp_path.rglob("*") if path.is_file())
    repository_directory = tmp_path / str(NOTES_REPOSITORY)
    assert written == sorted(
        [repository_directory / SiteFile.PAGE]
        + [
            repository_directory / plan / file
            for plan in PUBLISHED_PLANS
            for file in (SiteFile.PAGE, SiteFile.ITEM_RECORDS)
        ]
    )


def test_build_leaves_out_a_plan_whose_manifest_fails_validation(
    site: RepositorySite, tmp_path: Path
):
    """
    Build leaves out a plan whose manifest fails validation.
    """
    repository = site.build(output=tmp_path)
    assert [summary.id for summary in repository.plans] == list(PUBLISHED_PLANS)


def test_build_reports_a_plan_whose_manifest_fails_validation(
    site: RepositorySite, tmp_path: Path
):
    """
    Build reports a plan whose manifest fails validation.
    """
    broken = PlanSource.from_directory(directory=SitePlan.BROKEN.directory)
    problems = PlanValidator(
        manifest=broken.manifest, plan_directory=site.plan_directory
    ).problems
    repository = site.build(output=tmp_path)
    assert repository.skipped_plans == [
        SkippedPage(
            repository=NOTES_REPOSITORY,
            plan_id=SitePlan.BROKEN,
            reason=PlanValidationError(problems=problems).error_message(),
        )
    ]


def test_the_index_names_every_plan_it_left_out(site: RepositorySite, tmp_path: Path):
    """
    The index names every plan it left out.
    """
    repository = site.build(output=tmp_path)
    (skipped,) = repository.skipped_plans
    assert skipped.site_path in page_of(tmp_path)


def test_build_links_each_plan_to_its_page_on_the_site(
    site: RepositorySite, tmp_path: Path
):
    """
    Build links each plan to its page on the site.
    """
    repository = site.build(output=tmp_path)
    index = page_of(tmp_path)
    for summary in repository.plans:
        assert summary.page_url == site.plan_url(directory_name=summary.id)
        assert link_to(summary.page_url) in index


def test_every_page_links_back_up_to_the_hub_and_its_index(
    site: RepositorySite, tmp_path: Path
):
    """
    Every page links back up to the hub and its index.
    """
    site.build(output=tmp_path)
    plan_page = page_of(tmp_path, SitePlan.FIRST)
    assert link_to(SiteSampleText.SITE_URL) in page_of(tmp_path)
    assert link_to(SiteSampleText.SITE_URL) in plan_page
    assert link_to(REPOSITORY_URL) in plan_page


def test_every_plan_page_shows_the_repositorys_rules(
    site: RepositorySite, tmp_path: Path
):
    """
    Every plan page shows the repositorys rules.
    """
    site.build(output=tmp_path)
    rules = RepositoryRules.from_yaml(
        text=DatasetLocation.REPOSITORY_RULES.read_text(encoding="utf-8")
    )
    for plan in PUBLISHED_PLANS:
        page = page_of(tmp_path, plan)
        assert all(html.escape(rule.text) in page for rule in rules.rules)


def test_build_counts_done_items_from_the_manifest(
    site: RepositorySite, tmp_path: Path
):
    """
    Build counts done items from the manifest.
    """
    first_plan = next(
        summary
        for summary in site.build(output=tmp_path).plans
        if summary.id == SitePlan.FIRST
    )
    statuses = [item.status for item in FIRST_PLAN.items]
    assert first_plan.done == statuses.count(ItemStatus.DONE)
    assert first_plan.total == len(statuses)


def test_the_repository_card_counts_every_plan(site: RepositorySite, tmp_path: Path):
    """
    The repository card counts every plan.
    """
    repository = site.build(output=tmp_path)
    assert repository.done == sum(plan.done for plan in repository.plans)
    assert repository.total == sum(plan.total for plan in repository.plans)


def first_plan_card(site: RepositorySite, output: Path) -> PlanSummary:
    """
    :param site: The repository site to build.
    :param output: The directory to build it into.
    :return: The first plan's card on the built index.
    """
    return next(
        summary
        for summary in site.build(output=output).plans
        if summary.id == SitePlan.FIRST
    )


def test_a_plan_card_counts_a_pull_request_out_of_draft_as_reviewed(
    site: RepositorySite,
    pull_request_source: RecordedPullRequestSource,
    tmp_path: Path,
):
    """
    A plan card counts a pull request out of draft as reviewed.
    """
    in_draft = first_plan_card(site, tmp_path / "draft")
    pull_request_source.records[OPEN_PULL_REQUEST] = PullRequestRecord(
        state=RestPullRequestState.OPEN, draft=False
    )
    out_of_draft = first_plan_card(site, tmp_path / "ready")
    assert out_of_draft.reviewed == in_draft.reviewed + 1


def test_a_plan_card_counts_every_item_with_a_pull_request_as_started(
    site: RepositorySite, tmp_path: Path
):
    """
    A plan card counts every item with a pull request as started.
    """
    assert first_plan_card(site, tmp_path).started == len(FIRST_PLAN.items)


def test_the_repository_card_counts_every_plan_s_started_and_reviewed_items(
    site: RepositorySite, tmp_path: Path
):
    """
    The repository card counts every plan s started and reviewed items.
    """
    repository = site.build(output=tmp_path)
    assert repository.started == sum(plan.started for plan in repository.plans)
    assert repository.reviewed == sum(plan.reviewed for plan in repository.plans)


def test_build_looks_up_every_referenced_pull_request_in_its_own_repository(
    site: RepositorySite, pull_request_source: RecordedPullRequestSource, tmp_path: Path
):
    """
    Build looks up every referenced pull request in its own repository.
    """
    site.build(output=tmp_path)
    assert pull_request_source.looked_up == [
        MERGED_PULL_REQUEST,
        OPEN_PULL_REQUEST,
        ELSEWHERE_PULL_REQUEST,
        OPEN_PULL_REQUEST,
    ]


def test_live_pull_requests_leave_out_a_number_the_repository_does_not_have(
    pull_request_source: RecordedPullRequestSource,
):
    """
    A pull request number its repository does not have is not in the live state.
    """
    live_pull_requests = pull_request_source.live_pull_requests_of(
        references=DependencyResolver(plan=FIRST_PLAN).pull_request_references
    )
    assert live_pull_requests.pull_requests_by_repository == {
        PLAN_REPOSITORY: {
            str(reference.number): pull_request_source.records[reference]
            for reference in (MERGED_PULL_REQUEST, OPEN_PULL_REQUEST)
        }
    }


def test_a_plan_page_links_a_dependency_in_another_plan_to_its_card_there(
    site: RepositorySite, tmp_path: Path
):
    """
    A plan page links a dependency in another plan to its card there.
    """
    site.build(output=tmp_path)
    second_plan = Plan.from_mapping(
        data=PlanSource.from_directory(directory=SitePlan.SECOND.directory).manifest
    )
    reference = DependencyReference.from_text(text=second_plan.items[0].depends_on[0])
    dependency = next(
        item
        for item in FIRST_PLAN.items
        if item.identifier == reference.item_identifier
    )
    card_url = f"{site.plan_url(directory_name=reference.plan_id)}#{dependency.anchor}"
    assert link_to(card_url) in page_of(tmp_path, SitePlan.SECOND)


def test_a_plan_page_lays_out_a_column_per_wave(site: RepositorySite, tmp_path: Path):
    """
    A plan page lays out a column per wave.
    """
    site.build(output=tmp_path)
    page = page_of(tmp_path, SitePlan.FIRST)
    for wave in FIRST_PLAN.waves:
        assert f'id="wave-{wave.id}"' in page


def test_every_page_links_the_site_stylesheet(site: RepositorySite, tmp_path: Path):
    """
    Every page links the site stylesheet.
    """
    site.build(output=tmp_path)
    for plan in (None, *PUBLISHED_PLANS):
        assert link_to(site.site_assets.stylesheet_url) in page_of(tmp_path, plan)


def assert_shows_logo(*, page: str, logo_url: str) -> None:
    """
    Assert that *page* has the logo at *logo_url* as its icon and in its masthead.
    """
    head, body = page.split("</head>")
    assert f'<link rel="icon" type="image/svg+xml" {link_to(logo_url)}>' in head
    masthead = body.split('<header class="masthead">')[1].split("</header>")[0]
    assert f'src="{logo_url}" alt=""' in masthead


def test_every_page_shows_the_site_logo(site: RepositorySite, tmp_path: Path):
    """
    A repository's index and each plan's page show the logo.
    """
    site.build(output=tmp_path)
    for plan in (None, *PUBLISHED_PLANS):
        assert_shows_logo(
            page=page_of(tmp_path, plan), logo_url=site.site_assets.logo_url
        )


def test_a_plan_page_shows_the_ci_and_assignees_of_an_open_pull_request(
    dataset_notes: NotesBranch, tmp_path: Path
):
    """
    A plan page shows the ci and assignees of an open pull request.
    """
    check_state = CombinedCheckState.FAILURE
    open_pull_request = PullRequestRecord(
        state=RestPullRequestState.OPEN,
        check_state=check_state,
        assignees=[SiteSampleText.ASSIGNEE.value],
    )
    site = RepositorySite(
        address=SiteAddress(site_url=SiteSampleText.SITE_URL),
        pull_request_source=RecordedPullRequestSource(
            records={OPEN_PULL_REQUEST: open_pull_request}
        ),
        notes=dataset_notes,
    )
    site.build(output=tmp_path)
    page = page_of(tmp_path, SitePlan.FIRST)
    assert f'class="chip {ChipTone.from_check_state(check_state=check_state)}"' in page
    assert f"@{SiteSampleText.ASSIGNEE}" in page


def test_build_links_the_tracking_issue_on_the_plan_page(
    site: RepositorySite, tmp_path: Path
):
    """
    Build links the tracking issue on the plan page.
    """
    site.build(output=tmp_path)
    tracking_url = PLAN_REPOSITORY.issue_url(number=FIRST_PLAN.tracking_issue)
    assert tracking_url in page_of(tmp_path, SitePlan.FIRST)


# %% the whole site


@pytest.fixture
def hub_site(
    pull_request_source: RecordedPullRequestSource, dataset_remotes: Path
) -> HubSite:
    """
    A site whose hub lists the notes repository, published from the dataset's plans, and
    a repository with no notes branch.
    """
    listed = (SiteRepository.NOTES.value, SiteRepository.MISSING.value)
    hub = PlanHub(
        registry=str(NOTES_REPOSITORY),
        repositories=[str(repository) for repository in listed],
    )
    return HubSite(
        address=SiteAddress(site_url=SiteSampleText.SITE_URL),
        pull_request_source=pull_request_source,
        hub=hub,
        publication_scope=EveryRepository(),
        remote_root=str(dataset_remotes),
        priority_policy=DefaultPriorityPolicy.read_shipped(),
    )


# %% whom the site is built for


@pytest.fixture
def repository_owner() -> GitHubAccount:
    """
    The person owning the repository the site is published from, who picked
    :data:`OWN_PICK` in the dataset's notes.
    """
    return GitHubAccount(login="a-standard-builder")


@pytest.fixture
def run_in_actions(
    monkeypatch: pytest.MonkeyPatch, repository_owner: GitHubAccount
) -> None:
    """
    A GitHub Actions run of a repository :func:`repository_owner` owns.
    """
    monkeypatch.setenv(GitHubActionsVariable.ACTIONS, EnvironmentFlag.TRUE)
    monkeypatch.setenv(GitHubActionsVariable.REPOSITORY_OWNER, repository_owner.login)


def test_a_build_whose_token_names_no_account_is_for_the_repositorys_owner(
    run_in_actions: None,
    hub_site: HubSite,
    pull_request_source: RecordedPullRequestSource,
    repository_owner: GitHubAccount,
    tmp_path: Path,
):
    """
    The owner's own model scale applies.
    """
    pull_request_source.personal_accounts[repository_owner.login] = repository_owner
    assert hub_site.built_repositories == {}

    hub_site.build(output=tmp_path)

    [site] = hub_site.built_repositories.values()
    assert (hub_site.builder, site.model_scale) == (repository_owner, OWN_PICK)


def test_a_build_whose_token_names_an_account_is_for_that_account(
    run_in_actions: None,
    hub_site: HubSite,
    pull_request_source: RecordedPullRequestSource,
    repository_owner: GitHubAccount,
):
    """
    The owner does not displace the account GitHub names.
    """
    pull_request_source.personal_accounts[repository_owner.login] = repository_owner
    pull_request_source.reading_account = GitHubAccount(login="a-reading-account")

    assert hub_site.builder == pull_request_source.reading_account


def test_a_build_outside_actions_is_not_taken_to_be_for_the_repositorys_owner(
    run_in_actions: None,
    monkeypatch: pytest.MonkeyPatch,
    hub_site: HubSite,
    pull_request_source: RecordedPullRequestSource,
    repository_owner: GitHubAccount,
):
    """
    The same owner, without Actions.
    """
    monkeypatch.delenv(GitHubActionsVariable.ACTIONS)
    pull_request_source.personal_accounts[repository_owner.login] = repository_owner

    assert hub_site.builder is None


def test_a_build_for_no_known_person_says_no_issue_counts_as_assigned(
    run_in_actions: None, hub_site: HubSite, caplog: pytest.LogCaptureFixture
):
    """
    The owner is an organization or cannot be read, so the source gives no person.
    """
    assert hub_site.builder is None
    assert "assigned to you" in caplog.text


def test_a_run_naming_no_owner_is_for_no_known_person(
    run_in_actions: None, monkeypatch: pytest.MonkeyPatch, hub_site: HubSite
):
    """
    Nobody can be looked up.
    """
    monkeypatch.delenv(GitHubActionsVariable.REPOSITORY_OWNER)

    assert hub_site.builder is None


def test_the_hub_links_every_repository_and_reports_one_it_cannot_fetch(
    hub_site: HubSite, tmp_path: Path
):
    """
    The hub links every repository and reports one it cannot fetch.
    """
    summary = hub_site.build(output=tmp_path / "site")

    hub_page = (tmp_path / "site" / SiteFile.PAGE).read_text(encoding="utf-8")
    assert link_to(REPOSITORY_URL) in hub_page
    repositories = summary.repositories
    assert [len(repository.plans) for repository in repositories] == [
        len(PUBLISHED_PLANS),
        0,
    ]
    assert repositories[1].left_out_reason
    assert summary.done == sum(repository.done for repository in repositories)
    assert summary.total == sum(repository.total for repository in repositories)
    assert summary.started == sum(repository.started for repository in repositories)
    assert summary.reviewed == sum(repository.reviewed for repository in repositories)
    assert summary.progress_label in hub_page
    assert (tmp_path / "site" / SiteFile.NO_JEKYLL).exists()


def test_a_site_with_no_repository_built_needs_no_token(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    """
    Nothing is read from GitHub, not even for the ranking.
    """
    monkeypatch.setattr(GitHubRestClient, "found_credential", None)
    site = HubSite(
        address=SiteAddress(site_url=SiteSampleText.SITE_URL),
        pull_request_source=GitHubPullRequestSource(client=GitHubRestClient()),
        hub=PlanHub(
            registry=str(NOTES_REPOSITORY),
            repositories=[str(SiteRepository.MISSING.value)],
        ),
        publication_scope=EveryRepository(),
        remote_root=str(tmp_path),
        priority_policy=DefaultPriorityPolicy.read_shipped(),
    )

    site.build(output=tmp_path / "site")

    assert (tmp_path / "site" / SiteFile.PAGE).exists()


def test_the_site_reports_every_plan_and_repository_it_left_out(
    hub_site: HubSite, tmp_path: Path
):
    """
    The site reports every plan and repository it left out.
    """
    summary = hub_site.build(output=tmp_path / "site")
    readable, unreadable = summary.repositories
    assert summary.skipped_pages == [
        *readable.skipped_plans,
        SkippedPage(
            repository=SiteRepository.MISSING.value,
            reason=unreadable.left_out_reason,
        ),
    ]


def test_the_hub_names_every_plan_and_repository_it_left_out(
    hub_site: HubSite, tmp_path: Path
):
    """
    The hub names every plan and repository it left out.
    """
    summary = hub_site.build(output=tmp_path / "site")
    hub_page = (tmp_path / "site" / SiteFile.PAGE).read_text(encoding="utf-8")
    for skipped in summary.skipped_pages:
        assert skipped.site_path in hub_page


def test_the_site_build_writes_the_stylesheet_its_pages_link(
    hub_site: HubSite, tmp_path: Path
):
    """
    The site build writes the stylesheet its pages link.
    """
    output = tmp_path / "site"
    hub_site.build(output=output)
    assert (output / SiteFile.STYLESHEET).read_text(
        encoding="utf-8"
    ) == SiteStylesheet().render()
    page = TextFile(path=output / SiteFile.PAGE).read()
    assert link_to(hub_site.site_assets.stylesheet_url) in page


def test_the_site_build_writes_the_logo_its_pages_show(
    hub_site: HubSite, tmp_path: Path
):
    """
    The site build writes the logo that the hub shows beside its name and as its icon.
    """
    output = tmp_path / "site"
    hub_site.build(output=output)
    assert (output / SiteFile.LOGO).read_bytes() == SiteTemplate.LOGO.read_bytes()
    page = TextFile(path=output / SiteFile.PAGE).read()
    assert_shows_logo(page=page, logo_url=hub_site.site_assets.logo_url)


def test_the_site_build_writes_its_digest(hub_site: HubSite, tmp_path: Path):
    """
    The site build writes its digest.
    """
    output = tmp_path / "site"
    hub_site.build(output=output)
    assert (output / SiteFile.DIGEST).read_text(
        encoding="utf-8"
    ) == f"{SiteDigest(site_directory=output).value}\n"


# %% the site's digest


def test_two_builds_of_the_same_plans_have_the_same_digest(
    site: RepositorySite, tmp_path: Path
):
    """
    Two builds of the same plans have the same digest.
    """
    site.build(output=tmp_path / "first")
    site.build(output=tmp_path / "second")
    assert (
        SiteDigest(site_directory=tmp_path / "first").value
        == SiteDigest(site_directory=tmp_path / "second").value
    )


def test_the_digest_changes_when_a_page_changes(site: RepositorySite, tmp_path: Path):
    """
    The digest changes when a page changes.
    """
    site.build(output=tmp_path)
    published = SiteDigest(site_directory=tmp_path).value
    index = tmp_path / str(NOTES_REPOSITORY) / SiteFile.PAGE
    index.write_text(
        f"{index.read_text(encoding='utf-8')}{SiteSampleText.SITE_URL}",
        encoding="utf-8",
    )
    assert SiteDigest(site_directory=tmp_path).value != published


def test_the_digest_changes_when_a_page_is_removed(
    site: RepositorySite, tmp_path: Path
):
    """
    The digest changes when a page is removed.
    """
    site.build(output=tmp_path)
    published = SiteDigest(site_directory=tmp_path).value
    (tmp_path / str(NOTES_REPOSITORY) / SitePlan.SECOND / SiteFile.PAGE).unlink()
    assert SiteDigest(site_directory=tmp_path).value != published


def test_the_digest_leaves_out_its_own_file(site: RepositorySite, tmp_path: Path):
    """
    The digest leaves out its own file.
    """
    site.build(output=tmp_path)
    published = SiteDigest(site_directory=tmp_path).value
    SiteDigest(site_directory=tmp_path).write()
    assert SiteDigest(site_directory=tmp_path).value == published


# %% a repository the build cannot read


def unreadable_elsewhere_site(
    dataset_notes: NotesBranch, refusal: HTTPStatus = HTTPStatus.NOT_FOUND
) -> RepositorySite:
    """
    :param dataset_notes: The dataset's notes branch.
    :param refusal: The status the read of the other repository is refused with.
    :return: A site over it whose pull request source reads the first plan's default
        repository, its pull requests and its tracking issue, and is refused the other
        repository.
    """
    return RepositorySite(
        address=SiteAddress(site_url=SiteSampleText.SITE_URL),
        pull_request_source=GitHubPullRequestSource(
            client=RecordedGitHubClient(
                responses={
                    **details_of(PLAN_REPOSITORY),
                    f"/{PLAN_REPOSITORY.issue_path(number=FIRST_PLAN.tracking_issue)}": {
                        PullRequestField.HTML_URL.key: PLAN_REPOSITORY.issue_url(
                            number=FIRST_PLAN.tracking_issue
                        )
                    },
                },
                pages={
                    listing_path(PLAN_REPOSITORY): [
                        [
                            api_pull_request(reference)
                            for reference in (MERGED_PULL_REQUEST, OPEN_PULL_REQUEST)
                        ]
                    ]
                },
                refusal=refusal,
            )
        ),
        notes=dataset_notes,
    )


def test_build_publishes_a_plan_whose_item_is_on_a_repository_it_cannot_read(
    dataset_notes: NotesBranch, tmp_path: Path
):
    """
    Build publishes a plan whose item is on a repository it cannot read.
    """
    unreadable_elsewhere_site(dataset_notes).build(output=tmp_path)
    assert (tmp_path / str(NOTES_REPOSITORY) / SitePlan.FIRST / SiteFile.PAGE).exists()


def test_build_fails_when_a_repository_s_read_fails_other_than_by_refused_access(
    dataset_notes: NotesBranch, tmp_path: Path
):
    """
    Build fails when a repository s read fails other than by refused access.
    """
    with pytest.raises(GitHubRequestFailed) as failed:
        unreadable_elsewhere_site(dataset_notes, HTTPStatus.UNAUTHORIZED).build(
            output=tmp_path
        )
    assert failed.value.path == f"/{ELSEWHERE_PULL_REQUEST.repository.api_path}"


def access_warning_on(site: RepositorySite) -> str:
    """
    :param site: A site built by :func:`unreadable_elsewhere_site`.
    :return: The warning an item on the repository it was refused shows.
    """
    repository = ELSEWHERE_PULL_REQUEST.repository
    return ItemClassifier.access_warning_of(
        repository=repository,
        refusal=site.pull_request_source.read_failure_of(repository=repository),
    )


def test_an_item_on_a_repository_the_build_cannot_read_shows_how_to_let_it(
    dataset_notes: NotesBranch, tmp_path: Path
):
    """
    An item on a repository the build cannot read shows how to let it.
    """
    site = unreadable_elsewhere_site(dataset_notes)
    site.build(output=tmp_path)
    assert html.escape(access_warning_on(site)) in page_of(tmp_path, SitePlan.FIRST)


def test_build_reports_a_repository_it_cannot_read(
    dataset_notes: NotesBranch, tmp_path: Path, capsys: pytest.CaptureFixture
):
    """
    Build reports a repository it cannot read.
    """
    site = unreadable_elsewhere_site(dataset_notes)
    site.build(output=tmp_path)
    assert (
        f"{NOTES_REPOSITORY}/{SitePlan.FIRST}: {access_warning_on(site)}"
        in capsys.readouterr().err
    )


# %% when a plan page says its plan was created, changed and refreshed


def test_a_plan_page_shows_when_its_plan_was_created_and_last_modified(
    hub_site: HubSite, tmp_path: Path
):
    """
    A plan page shows when its plan was created and last modified.
    """
    output = tmp_path / "site"
    hub_site.build(output=output)

    notes = NotesBranch.fetch(
        repository=NOTES_REPOSITORY,
        branch=hub_site.hub.notes_branch,
        remote_root=hub_site.remote_root,
        scratch=tmp_path / "scratch",
    )
    history = notes.history_of(plan_directory_name=SitePlan.FIRST)
    page = page_of(output, SitePlan.FIRST)
    assert f'datetime="{history.created_at.isoformat()}"' in page
    assert f'datetime="{history.modified_at.isoformat()}"' in page


def test_a_plan_page_shows_the_build_time_as_its_last_refresh(
    site: RepositorySite, tmp_path: Path
):
    """
    A plan page shows the build time as its last refresh.
    """
    site.build(output=tmp_path)

    assert (
        f'{PlanTimeAttribute.REFRESHED} datetime="{site.built_at.isoformat()}"'
        in page_of(tmp_path, SitePlan.FIRST)
    )


def test_builds_at_different_times_of_the_same_plans_have_the_same_digest(
    site: RepositorySite, tmp_path: Path
):
    """
    Builds at different times of the same plans have the same digest.
    """
    later = dataclasses.replace(site, built_at=datetime(2030, 1, 1, tzinfo=UTC))

    site.build(output=tmp_path / "first")
    later.build(output=tmp_path / "second")

    assert (
        SiteDigest(site_directory=tmp_path / "first").value
        == SiteDigest(site_directory=tmp_path / "second").value
    )


def test_an_item_s_pull_request_chip_names_its_api_address(
    site: RepositorySite, tmp_path: Path
):
    """
    An item s pull request chip names its api address.
    """
    site.build(output=tmp_path)

    assert (
        f'{LiveStateAttribute.PULL_REQUEST}="{OPEN_PULL_REQUEST.api_url}"'
        in page_of(tmp_path, SitePlan.FIRST)
    )


# %% the scale a site is built with

BRANCH_DEFAULT = ModelScale.MAX
"""
The scale the dataset's branch default file holds, which is not
:attr:`ModelScale.STANDARD`, so a result that is it can only come from that file.
"""

OWN_PICK = ModelScale.STANDARD
"""
The scale the dataset's builder ``a-standard-builder`` picked for themselves.
"""


def site_built_as(
    pull_request_source, notes: NotesBranch, builder_login: str | None
) -> RepositorySite:
    """
    :param pull_request_source: Where the live pull request state comes from.
    :param notes: The notes branch the site is built over.
    :param builder_login: The login of the person building the site.
    :return: The site over *notes*, built by that person.
    """
    return RepositorySite(
        address=SiteAddress(site_url=SiteSampleText.SITE_URL),
        pull_request_source=pull_request_source,
        notes=notes,
        builder_login=builder_login,
    )


@pytest.mark.parametrize(
    ("builder_login", "expected"),
    [
        pytest.param("a-standard-builder", OWN_PICK, id="own file"),
        pytest.param(
            "a-builder-who-picked-none",
            BRANCH_DEFAULT,
            id="none picked: the branch default",
        ),
        pytest.param(None, BRANCH_DEFAULT, id="no login: the branch default"),
    ],
)
def test_a_site_is_built_with_the_scale_of_the_person_building_it(
    pull_request_source, dataset_notes, builder_login: str | None, expected: ModelScale
):
    """
    The builder's own scale applies; with none picked, or no login, the branch default.
    """
    site = site_built_as(pull_request_source, dataset_notes, builder_login)

    assert site.model_scale == expected


def test_a_site_is_built_with_the_own_scale_of_the_person_building_it(
    pull_request_source, dataset_notes
):
    """
    A builder who wrote their own table is recommended on it, not on a shipped scale.
    """
    site = site_built_as(pull_request_source, dataset_notes, "a-table-builder")

    assert (
        site.model_scale
        == ModelScaleSetting.from_file(
            path=DatasetLocation.SITE_PLANS.value
            / ProjectLocation.PERSONAL_MODEL_SCALES.name
            / ModelScaleSetting.personal_file_name(login="a-table-builder")
        ).scale
    )


@pytest.mark.parametrize(
    "builder_login",
    [
        pytest.param("a-standard-builder", id="a login"),
        pytest.param(None, id="no login"),
    ],
)
def test_a_site_is_built_with_the_standard_scale_when_nobody_picked_one(
    pull_request_source,
    tmp_path_factory: pytest.TempPathFactory,
    builder_login: str | None,
):
    """
    A notes branch with no branch default file and no personal file for the builder is
    on the safe side, the standard scale.
    """
    remotes = tmp_path_factory.mktemp("remotes")
    publish_notes(
        remotes,
        NOTES_REPOSITORY,
        {
            path.relative_to(DatasetLocation.SITE_PLANS.value): path.read_text(
                encoding="utf-8"
            )
            for path in DatasetLocation.SITE_PLANS.value.rglob("*")
            if path.is_file()
            and path.relative_to(DatasetLocation.SITE_PLANS.value).parts[0]
            not in {
                ProjectLocation.MODEL_SCALE.name,
                ProjectLocation.PERSONAL_MODEL_SCALES.name,
            }
        },
    )
    notes = NotesBranch.fetch(
        repository=NOTES_REPOSITORY,
        branch=PersonalNotesSetting.BRANCH.default,
        remote_root=str(remotes),
        scratch=tmp_path_factory.mktemp("scratch"),
    )

    assert (
        site_built_as(pull_request_source, notes, builder_login).model_scale
        == ModelScale.STANDARD
    )
