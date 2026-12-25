"""
Tests for basstler.plan.item_brief: the one brief a session reads before working a plan
item.
"""

from __future__ import annotations

import json
import sys
from dataclasses import replace
from typing import Any

import pytest
import yaml

from basstler.github import pull_request_source as pull_request_source_module
from basstler.github.pull_request_state import (
    LiveState,
    PullRequestRecord,
)
from basstler.github.repository import PullRequestReference, Repository
from basstler.github.repository_access import PullRequestListState
from basstler.github.states import RestPullRequestState
from basstler.github.tooling_labels import GitHubLabel
from basstler.locations import PluginLocation, ProjectLocation
from basstler.plan.check_dependency_readiness import ReadinessField
from basstler.plan.item_brief import (
    ItemBrief,
    ItemBriefCommandLine,
    ItemBriefKey,
    ItemBriefOption,
    ItemByBranch,
    ItemByIdentifier,
    main,
)
from basstler.plan.item_live_state import (
    CheckedSection,
    ItemLiveState,
    LiveStateKey,
    LiveStateSources,
    PullRequestStanding,
    UncheckedReason,
    UncheckedSection,
)
from basstler.plan.model import (
    ExternalDependency,
    ItemNotTrackedError,
    ItemStatus,
    ItemSummaryKey,
    ManifestKey,
    PlanDocument,
    PlanItem,
    PlanManifest,
    ReferenceSource,
)
from basstler.plan.repository_rules import RepositoryRules
from basstler.plan.size_limits import BRIEF_SIZE_LIMIT, Roadmap
from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.fixture_plans import FixturePlanId, ForeignItemId
from basstler_testing.github.pull_request_api import listing_path
from basstler_testing.github.recorded_client import RecordedGitHubClient
from basstler_testing.manifest_builders import ITEM_SOURCE
from basstler_testing.recorded_pull_requests import RecordedPullRequestSource
from basstler_testing.scratch_repository import ScratchRepository
from basstler_testing.upstream_reviews.replay import ReplayingRestClient

from .test_item_live_state import TRACKING_ISSUE_COMMENTS_PATH, FixedConflicts

# %% the briefed plan

BRIEFED_MANIFEST = PlanManifest.from_file(path=DatasetLocation.BRIEF_PLAN)
"""
The plan the tests publish and brief an item of.
"""

BRIEFED_ITEM = BRIEFED_MANIFEST.item_named(identifier="briefed-item")
"""
The item every brief is read for.
"""

BRIEFED_ITEM_SELECTION = ItemByIdentifier(identifier=BRIEFED_ITEM.identifier)
"""
The selection a brief is read with unless a test names another.
"""

FOREIGN_MANIFEST = PlanManifest.from_file(
    path=DatasetLocation.PLANS / FixturePlanId.OTHER / PlanDocument.MANIFEST
)
"""
The other plan one of the briefed item's dependencies belongs to.
"""

UNREAD_LIVE_STATE = ItemLiveState(
    pull_request=PullRequestStanding(reference=None, state=LiveState.NO_PULL_REQUEST),
    readings={},
)
"""
The live state of a brief built directly, whose tests are not about it.
"""


def pull_request_of(
    manifest: PlanManifest, item_identifier: str
) -> PullRequestReference:
    """
    :param manifest: The plan the item belongs to.
    :param item_identifier: The item's id.
    :return: The item's pull request, on the plan's default repository.
    """
    return PullRequestReference(
        repository=Repository.parse(
            text=manifest.content[ManifestKey.DEFAULT_REPOSITORY.key]
        ),
        number=manifest.item_named(identifier=item_identifier).content[
            ManifestKey.PULL_REQUEST_NUMBER.key
        ],
    )


@pytest.fixture
def pull_request_source() -> RecordedPullRequestSource:
    """
    :return: The dependencies' pull requests: one merged, one draft, and the foreign
        one out of draft.
    """
    return RecordedPullRequestSource(
        records={
            pull_request_of(BRIEFED_MANIFEST, "merged-dependency"): PullRequestRecord(
                state=RestPullRequestState.CLOSED, labels=[GitHubLabel.MERGED.value]
            ),
            pull_request_of(BRIEFED_MANIFEST, "draft-dependency"): PullRequestRecord(
                state=RestPullRequestState.OPEN, draft=True
            ),
            pull_request_of(FOREIGN_MANIFEST, ForeignItemId.READY): PullRequestRecord(
                state=RestPullRequestState.OPEN
            ),
        }
    )


@pytest.fixture
def briefed_repository(scratch_repository: ScratchRepository) -> ScratchRepository:
    """
    :return: A scratch repository whose notes branch carries the briefed plan and the
        other plan.
    """
    scratch_repository.install_hook_scripts(
        PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.name
    )
    scratch_repository.write(relative_path="README.md", content="scratch repo\n")
    scratch_repository.commit_everything(message="initial commit")
    scratch_repository.publish_notes_branch(
        files={
            PlanDocument.MANIFEST.path_within_notes_branch(
                plan_identifier=BRIEFED_MANIFEST.identifier
            ): DatasetLocation.BRIEF_PLAN.read_text(encoding="utf-8"),
            PlanDocument.ROADMAP.path_within_notes_branch(
                plan_identifier=BRIEFED_MANIFEST.identifier
            ): DatasetLocation.BRIEF_ROADMAP.read_text(encoding="utf-8"),
            ProjectLocation.PLAN_RULES: DatasetLocation.REPOSITORY_RULES.read_text(
                encoding="utf-8"
            ),
            PlanDocument.MANIFEST.path_within_notes_branch(
                plan_identifier=FOREIGN_MANIFEST.identifier
            ): (
                DatasetLocation.PLANS / FixturePlanId.OTHER / PlanDocument.MANIFEST
            ).read_text(encoding="utf-8"),
        }
    )
    scratch_repository.resolve_notes_remote_to()
    return scratch_repository


def read_brief(
    repository: ScratchRepository,
    pull_request_source: RecordedPullRequestSource,
    selection: ItemByIdentifier | ItemByBranch = BRIEFED_ITEM_SELECTION,
) -> dict[str, Any]:
    """
    :param repository: The repository whose notes branch carries the plan.
    :param pull_request_source: The live state of the dependencies' pull requests.
    :param selection: Which item to brief.
    :return: The brief, rendered and parsed back.
    """
    brief = ItemBrief.read(
        project_root=repository.project_root,
        plan_identifier=BRIEFED_MANIFEST.identifier,
        selection=selection,
        sources=sources_over(pull_request_source),
    )
    return yaml.safe_load(brief.render())


def sources_over(pull_request_source: RecordedPullRequestSource) -> LiveStateSources:
    """
    :param pull_request_source: The live state of the plan's pull requests.
    :return: Sources reading them, with a tracking issue no comment names the item on
        and no conflict.
    """
    return LiveStateSources(
        pull_requests=pull_request_source,
        client=ReplayingRestClient(responses={TRACKING_ISSUE_COMMENTS_PATH: [[]]}),
        conflicts=FixedConflicts(),
        reads_review_state=True,
    )


# %% the brief


def test_the_brief_holds_the_plan_header_and_the_item(
    briefed_repository: ScratchRepository,
    pull_request_source: RecordedPullRequestSource,
):
    """
    The brief holds the plan header and the item.
    """
    brief = read_brief(briefed_repository, pull_request_source)
    header = BRIEFED_MANIFEST.item_header(item=BRIEFED_ITEM)

    assert {key: brief[key] for key in header} == header


def test_the_brief_says_which_dependencies_are_ready_to_build_on(
    briefed_repository: ScratchRepository,
    pull_request_source: RecordedPullRequestSource,
):
    """
    The brief says which dependencies are ready to build on.
    """
    brief = read_brief(briefed_repository, pull_request_source)

    assert [
        (dependency[ReadinessField.IDENTIFIER], dependency[ReadinessField.IS_READY])
        for dependency in brief[ItemBriefKey.DEPENDENCIES]
    ] == list(
        zip(
            BRIEFED_ITEM.content[ManifestKey.DEPENDS_ON.key],
            [True, False, True],
            strict=True,
        )
    )


def test_the_brief_resolves_a_dependency_in_another_plan(
    briefed_repository: ScratchRepository,
    pull_request_source: RecordedPullRequestSource,
):
    """
    The brief resolves a dependency in another plan.
    """
    brief = read_brief(briefed_repository, pull_request_source)

    assert (
        brief[ItemBriefKey.DEPENDENCIES][-1][ReadinessField.TITLE]
        == FOREIGN_MANIFEST.item_named(identifier=ForeignItemId.READY).content[
            ManifestKey.TITLE.key
        ]
    )


def test_the_brief_holds_the_plans_standing_rules(
    briefed_repository: ScratchRepository,
    pull_request_source: RecordedPullRequestSource,
):
    """
    The brief holds the plans standing rules.
    """
    brief = read_brief(briefed_repository, pull_request_source)

    assert (
        brief[ItemSummaryKey.STANDING_RULES]
        == Roadmap.from_text(
            text=DatasetLocation.BRIEF_ROADMAP.read_text(encoding="utf-8")
        ).entries
    )


def test_the_standing_rules_are_measured_as_the_brief_prints_them():
    """
    The size the plan save warns on is the size the standing rules take in a brief.
    """
    roadmap = Roadmap.from_text(
        text=DatasetLocation.BRIEF_ROADMAP.read_text(encoding="utf-8")
    )
    rendered = ItemBrief(
        manifest=BRIEFED_MANIFEST,
        item=BRIEFED_ITEM,
        live_state=UNREAD_LIVE_STATE,
        dependencies=[],
        roadmap=roadmap,
        repository_rules=RepositoryRules(),
    ).render()
    printed_rules = rendered[
        rendered.index(f"{ItemSummaryKey.STANDING_RULES}:") :
    ].encode("utf-8")

    assert roadmap.printed_size == len(printed_rules)


def test_the_brief_holds_the_repositorys_rules(
    briefed_repository: ScratchRepository,
    pull_request_source: RecordedPullRequestSource,
):
    """
    The brief holds the repositorys rules.
    """
    brief = read_brief(briefed_repository, pull_request_source)

    assert brief[ItemBriefKey.REPOSITORY_RULES] == [
        {"id": rule.identifier, "text": rule.text}
        for rule in RepositoryRules.from_yaml(
            text=DatasetLocation.REPOSITORY_RULES.read_text(encoding="utf-8")
        ).rules
    ]


def test_a_repository_without_rules_is_briefed_with_none(
    briefed_repository: ScratchRepository,
    pull_request_source: RecordedPullRequestSource,
):
    """
    A repository without rules is briefed with none.
    """
    briefed_repository.remove_from_notes_branch(
        relative_path=ProjectLocation.PLAN_RULES
    )

    brief = read_brief(briefed_repository, pull_request_source)

    assert brief[ItemBriefKey.REPOSITORY_RULES] == []


def test_an_item_is_briefed_the_same_by_its_branch(
    briefed_repository: ScratchRepository,
    pull_request_source: RecordedPullRequestSource,
):
    """
    An item is briefed the same by its branch.
    """
    by_branch = read_brief(
        briefed_repository,
        pull_request_source,
        ItemByBranch(branch=BRIEFED_ITEM.content[ManifestKey.BRANCH.key]),
    )

    assert by_branch == read_brief(briefed_repository, pull_request_source)


def test_an_item_the_plan_does_not_track_is_refused(
    briefed_repository: ScratchRepository,
    pull_request_source: RecordedPullRequestSource,
):
    """
    An item the plan does not track is refused.
    """
    with pytest.raises(ItemNotTrackedError):
        read_brief(
            briefed_repository,
            pull_request_source,
            ItemByIdentifier(identifier="missing"),
        )


# %% the item's live state


def test_the_brief_holds_the_items_live_state(
    briefed_repository: ScratchRepository,
    pull_request_source: RecordedPullRequestSource,
):
    """
    The brief prints the item's live state as it reads it.
    """
    brief = read_brief(briefed_repository, pull_request_source)
    live_state = ItemLiveState.read(
        manifest=BRIEFED_MANIFEST,
        item=BRIEFED_ITEM,
        sources=sources_over(pull_request_source),
    ).to_json()

    assert {key: brief[key] for key in live_state} == live_state


def test_a_brief_with_a_busy_pull_request_fits_its_size_limit(
    briefed_repository: ScratchRepository,
    pull_request_source: RecordedPullRequestSource,
):
    """
    Every section full of long findings still leaves the whole brief within its limit.
    """
    long_finding = "x" * CheckedSection.maximum_finding_length * 2
    busy = ItemLiveState(
        pull_request=PullRequestStanding(
            reference=pull_request_of(BRIEFED_MANIFEST, "draft-dependency"),
            state=LiveState.OPEN_DRAFT,
        ),
        readings={
            key: CheckedSection(
                findings=[long_finding] * 20, findings_need_attention=True
            )
            for key in (
                LiveStateKey.CHECKS,
                LiveStateKey.UNRESOLVED_THREADS,
                LiveStateKey.CONFLICTS,
                LiveStateKey.TRACKING_ISSUE_MENTIONS,
            )
        }
        | {
            LiveStateKey.UPSTREAM: UncheckedSection(
                reason=UncheckedReason.UPSTREAM_NOT_MIRRORED
            )
        },
    )
    brief = replace(
        ItemBrief.read(
            project_root=briefed_repository.project_root,
            plan_identifier=BRIEFED_MANIFEST.identifier,
            selection=BRIEFED_ITEM_SELECTION,
            sources=sources_over(pull_request_source),
        ),
        live_state=busy,
    )

    assert len(brief.render().encode("utf-8")) <= BRIEF_SIZE_LIMIT


# %% command line


def test_the_command_prints_the_brief(
    briefed_repository: ScratchRepository,
    pull_request_source: RecordedPullRequestSource,
    capsys: pytest.CaptureFixture[str],
):
    """
    The command line prints the same brief :meth:`ItemBrief.read` builds.
    """
    ItemBriefCommandLine(
        sources=sources_over(pull_request_source),
        project_root=briefed_repository.project_root,
    ).app(
        [
            ItemBriefOption.PLAN,
            BRIEFED_MANIFEST.identifier,
            ItemBriefOption.ITEM,
            BRIEFED_ITEM.identifier,
        ],
        result_action="return_value",
    )

    assert yaml.safe_load(capsys.readouterr().out) == read_brief(
        briefed_repository, pull_request_source
    )


def test_the_program_prints_the_brief_its_arguments_ask_for(
    briefed_repository: ScratchRepository,
    pull_request_source: RecordedPullRequestSource,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    """
    The item is chosen by the program's own arguments, in the plan of the directory it
    runs in.
    """
    monkeypatch.setattr(
        LiveStateSources,
        "from_environment",
        lambda *, project_root: sources_over(pull_request_source),
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "item_brief",
            ItemBriefOption.PLAN,
            BRIEFED_MANIFEST.identifier,
            ItemBriefOption.ITEM,
            BRIEFED_ITEM.identifier,
        ],
    )
    monkeypatch.chdir(briefed_repository.project_root)

    main()

    assert yaml.safe_load(capsys.readouterr().out) == read_brief(
        briefed_repository, pull_request_source
    )


def test_the_command_leaves_the_upstream_of_a_forked_plan_repository_unread(
    briefed_repository: ScratchRepository,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    The command never reads a fork's upstream.
    """
    plan_repository = Repository.parse(
        text=BRIEFED_MANIFEST.content[ManifestKey.DEFAULT_REPOSITORY.key]
    )
    fork = json.loads(DatasetLocation.REPOSITORY_FORK.read_text(encoding="utf-8"))
    upstream = Repository.parse(text=fork["parent"]["full_name"])
    client = RecordedGitHubClient(
        responses={f"/{plan_repository.api_path}": fork},
        pages={
            listing_path(plan_repository): [[]],
            listing_path(upstream, PullRequestListState.OPEN): [[]],
            TRACKING_ISSUE_COMMENTS_PATH: [[]],
        },
    )
    monkeypatch.setattr(pull_request_source_module, "GitHubRestClient", lambda: client)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "item_brief",
            ItemBriefOption.PLAN,
            BRIEFED_MANIFEST.identifier,
            ItemBriefOption.ITEM,
            BRIEFED_ITEM.identifier,
        ],
    )
    monkeypatch.chdir(briefed_repository.project_root)

    main()

    assert [
        path for path in client.reads if path.startswith(f"/{upstream.api_path}/")
    ] == []


# %% work stacked on that was not handed over


def test_the_brief_of_an_item_with_external_dependencies_says_what_to_do_with_them():
    """
    The session continuing the item is told to decide what to do with the external work,
    and the records it decides from are the item's own.
    """
    record = ExternalDependency(
        reference="other-plan/some-item",
        title="Some item",
        status=ItemStatus.IN_PROGRESS,
        plan_description="What the other plan is for.",
    )
    item = PlanItem(
        content={
            **BRIEFED_ITEM.content,
            ManifestKey.EXTERNAL_DEPENDENCIES.key: [record.content],
        }
    )

    brief = yaml.safe_load(
        ItemBrief(
            manifest=BRIEFED_MANIFEST,
            item=item,
            live_state=UNREAD_LIVE_STATE,
            dependencies=[],
            roadmap=Roadmap(entries=[], format_violations=[]),
            repository_rules=RepositoryRules(),
        ).render()
    )

    assert brief[ItemBriefKey.EXTERNAL_DEPENDENCIES_GUIDANCE] == (
        ExternalDependency.guidance
    )


def test_the_brief_of_an_item_without_external_dependencies_has_no_such_guidance(
    briefed_repository: ScratchRepository,
    pull_request_source: RecordedPullRequestSource,
):
    """
    The brief of an item without external dependencies has no such guidance.
    """
    brief = read_brief(briefed_repository, pull_request_source)

    assert ItemBriefKey.EXTERNAL_DEPENDENCIES_GUIDANCE not in brief


# %% pages to read while implementing the item


def test_the_brief_of_an_item_with_sources_says_to_read_and_compare_with_them():
    """
    An item naming sources is told to read and compare with them.
    """
    item = PlanItem(
        content={
            **BRIEFED_ITEM.content,
            ManifestKey.SOURCES.key: [ITEM_SOURCE.to_json()],
        }
    )

    brief = yaml.safe_load(
        ItemBrief(
            manifest=BRIEFED_MANIFEST,
            item=item,
            live_state=UNREAD_LIVE_STATE,
            dependencies=[],
            roadmap=Roadmap(entries=[], format_violations=[]),
            repository_rules=RepositoryRules(),
        ).render()
    )

    assert brief[ItemBriefKey.SOURCES_GUIDANCE] == ReferenceSource.guidance


def test_the_brief_of_an_item_without_sources_has_no_such_guidance(
    briefed_repository: ScratchRepository,
    pull_request_source: RecordedPullRequestSource,
):
    """
    The brief of an item without sources has no such guidance.
    """
    brief = read_brief(briefed_repository, pull_request_source)

    assert ItemBriefKey.SOURCES_GUIDANCE not in brief
