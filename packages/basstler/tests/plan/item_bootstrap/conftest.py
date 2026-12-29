"""
Scratch repositories with a plan published, for the item-bootstrap commands to run
against.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

import pytest
import yaml

from basstler.locations import BasstlerVariable, ClaudeCodeVariable, PluginLocation
from basstler.plan.locations import PlanPluginLocation
from basstler.plan.item_bootstrap.manifest_text import ManifestText
import basstler.github
from basstler.plan.model import ItemStatus, ManifestKey, PlanDocument, PlanManifest
from basstler.plan_site import build_start
from basstler.plan_site.hub import PlanHub
from basstler.plan_site.locations import SiteProjectLocation
from basstler.text_file import TextFile

from basstler_testing.constants.environment import PullRequestStubVariable
from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.constants.site import SiteRepository, SiteSampleText
from basstler_testing.plan.concurrent_edits import read_version, set_item_fields
from basstler_testing.recorded_pull_requests import MERGED
from basstler_testing.scratch_repository import ScratchRepository
from .bootstrap_scenario import (
    EXISTING_ITEM,
    INDENTLESS_PLAN_MANIFEST,
    PLAN_IDENTIFIER,
    PLAN_MANIFEST,
    PLAN_MANIFEST_WITH_AN_ITEM_IN_BRACES,
    PLAN_ROADMAP,
    SECOND_ITEM,
    item_named,
    update_request,
)

# %% fixtures


def repository_publishing(
    scratch_repository: ScratchRepository, manifest: str
) -> ScratchRepository:
    """
    Install the hook scripts the commands drive and publish a plan on the notes branch.

    :param scratch_repository: The initialized scratch repository and notes remote.
    :param manifest: The plan manifest to publish.
    :return: The same repository, ready to bootstrap an item in.
    """
    scratch_repository.install_hook_scripts(
        PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.name,
        PlanPluginLocation.PLAN_SAVING_SCRIPT.name,
    )
    scratch_repository.install_package()
    scratch_repository.write(relative_path="README.md", content="scratch repo\n")
    scratch_repository.commit_everything(message="initial commit")
    scratch_repository.publish_notes_branch(
        files={
            PlanDocument.MANIFEST.path_within_notes_branch(
                plan_identifier=PLAN_IDENTIFIER
            ): manifest,
            PlanDocument.ROADMAP.path_within_notes_branch(
                plan_identifier=PLAN_IDENTIFIER
            ): (PLAN_ROADMAP),
        }
    )
    scratch_repository.resolve_notes_remote_to()
    scratch_repository.serve_origin_as(
        clone_url=PlanManifest(
            content=yaml.safe_load(manifest)
        ).default_repository.clone_url
    )
    return scratch_repository


@pytest.fixture
def bootstrap_repository(scratch_repository: ScratchRepository) -> ScratchRepository:
    """
    :return: A scratch repository with the fixture plan published.
    """
    return repository_publishing(scratch_repository, PLAN_MANIFEST)


@pytest.fixture
def repository_with_an_item_in_braces(
    scratch_repository: ScratchRepository,
) -> ScratchRepository:
    """
    :return: A scratch repository whose published plan writes an item in braces.
    """
    return repository_publishing(
        scratch_repository, PLAN_MANIFEST_WITH_AN_ITEM_IN_BRACES
    )


@pytest.fixture
def untracked_plan_repository(
    scratch_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
) -> ScratchRepository:
    """
    :return: A scratch repository with the fixture plan published without its tracking
        issue, on a notes branch the plan site lists, saved to outside a cloud session
        and without starting the site's build.
    """
    manifest = ManifestText.from_text(manifest_text=PLAN_MANIFEST)
    repository = repository_publishing(
        scratch_repository,
        manifest.replace_lines(
            bounds=manifest.top_level_section(key=ManifestKey.TRACKING_ISSUE.key),
            replacement=[],
        ),
    )
    repository.replace_package_module(
        module=build_start, stand_in=DatasetLocation.BUILD_START_STUB
    )
    repository.replace_package_module(
        module=basstler.github, stand_in=DatasetLocation.PULL_REQUEST_SOURCE_RECORDING
    )
    monkeypatch.delenv(ClaudeCodeVariable.REMOTE, raising=False)
    repository.serve_notes_remote_as(clone_url=SiteRepository.NOTES.value.clone_url)
    repository.update_notes_branch_file(
        relative_path=SiteProjectLocation.PLAN_HUB,
        content=PlanHub(
            registry=str(SiteRepository.NOTES.value),
            site_url=SiteSampleText.SITE_URL.value,
        ).to_text(),
    )
    return repository


@pytest.fixture
def indentless_plan_repository(
    scratch_repository: ScratchRepository,
) -> ScratchRepository:
    """
    :return: A scratch repository whose published plan writes its items flush with
        ``items:``.
    """
    return repository_publishing(scratch_repository, INDENTLESS_PLAN_MANIFEST)


@pytest.fixture
def shared_identifier_plan_repository(
    scratch_repository: ScratchRepository,
) -> ScratchRepository:
    """
    :return: A scratch repository whose published plan gives its wave, track and item
        one id.
    """
    return repository_publishing(
        scratch_repository,
        DatasetLocation.SHARED_IDENTIFIER_PLAN.read_text(encoding="utf-8"),
    )


# %% a plan with one item left


@pytest.fixture
def repository_with_one_item_left(
    bootstrap_repository: ScratchRepository,
) -> ScratchRepository:
    """
    :return: A scratch repository whose plan has only :data:`EXISTING_ITEM` left.
    """
    update_request(
        item_identifier=SECOND_ITEM,
        values_by_key={ManifestKey.STATUS: ItemStatus.DONE.value},
    ).update(project_root=bootstrap_repository.project_root)
    return bootstrap_repository


# %% plans whose second item has just merged


def publish_dependency_and_report_second_item_merged(
    repository: ScratchRepository,
    *,
    dependent: str,
    dependency: str,
    recording: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> ScratchRepository:
    """
    Publish the fixture plan with one item depending on the other, and have GitHub
    report the pull request of :data:`SECOND_ITEM` merged, which the plan still records
    in progress.

    :param repository: The scratch repository the fixture plan is published in.
    :param dependent: The item that depends on the other.
    :param dependency: The item it depends on.
    :param recording: Where to write what GitHub reports.
    :param monkeypatch: What sets the environment the save reads the report through.
    :return: The same repository.
    """
    repository.update_notes_branch_file(
        relative_path=PlanDocument.MANIFEST.path_within_notes_branch(
            plan_identifier=PLAN_IDENTIFIER
        ),
        content=set_item_fields(
            read_version(), dependent, {ManifestKey.DEPENDS_ON: [dependency]}
        ).manifest_text,
    )
    repository.replace_package_module(
        module=basstler.github, stand_in=DatasetLocation.PULL_REQUEST_SOURCE_RECORDING
    )
    plan_repository = PlanManifest.from_yaml(text=PLAN_MANIFEST).default_repository
    number = item_named(PLAN_MANIFEST, SECOND_ITEM)[ManifestKey.PULL_REQUEST_NUMBER.key]
    TextFile(path=recording).write(
        text=json.dumps(
            {str(plan_repository): {str(number): asdict(MERGED)}},
            default=datetime.isoformat,
        )
    )
    monkeypatch.setenv(PullRequestStubVariable.RECORDING, recording.as_posix())
    monkeypatch.setenv(BasstlerVariable.PLUGIN_ROOT, repository.plugin_root.as_posix())
    return repository


@pytest.fixture
def repository_with_a_merged_dependency(
    bootstrap_repository: ScratchRepository,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> ScratchRepository:
    """
    :return: A scratch repository whose plan has :data:`EXISTING_ITEM` depend on
        :data:`SECOND_ITEM`, which has just merged.
    """
    return publish_dependency_and_report_second_item_merged(
        bootstrap_repository,
        dependent=EXISTING_ITEM,
        dependency=SECOND_ITEM,
        recording=tmp_path / "merged-dependency.json",
        monkeypatch=monkeypatch,
    )


@pytest.fixture
def repository_with_a_merged_dependent(
    bootstrap_repository: ScratchRepository,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> ScratchRepository:
    """
    :return: A scratch repository whose plan has :data:`SECOND_ITEM`, which has just
        merged, depend on :data:`EXISTING_ITEM`.
    """
    return publish_dependency_and_report_second_item_merged(
        bootstrap_repository,
        dependent=SECOND_ITEM,
        dependency=EXISTING_ITEM,
        recording=tmp_path / "merged-dependent.json",
        monkeypatch=monkeypatch,
    )
