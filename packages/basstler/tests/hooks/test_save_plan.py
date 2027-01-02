"""
Integration tests for save-plan.sh's argument validation and CLAUDE.local.md.

marker-block extraction, run against a local `git init --bare` fixture instead of a
real remote - no network access or real personal-notes branch involved.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from enum import StrEnum
from pathlib import Path

import pytest
import yaml

from basstler.git_option import GitOption
from basstler.git_subcommand import (
    GitSubcommand,
    RemoteAction,
    RemoteSubcommand,
)
from basstler.plan.exceptions import (
    ItemWithoutIdentifier,
    PlanInAnotherRepository,
    UnknownManifestValue,
)
from basstler.exit_codes import ManifestToolsExitCode
from basstler.github.repository import Repository
from basstler.locations import PluginLocation, ProjectLocation
from basstler.plan.locations import PlanPluginLocation
from basstler.plan_site.locations import SiteProjectLocation
from basstler.personal_notes import access
from basstler.plan.item_bootstrap.vocabulary import PlanSavingOption
from basstler.plan.deferred_dependencies import DeferredDependencyReport
from basstler.plan.merge import PlanVersion
import basstler.github
from basstler.plan.model import ItemStatus, ManifestKey, PlanDocument, PlanManifest
from basstler.plan.work_classification import WorkKind
from basstler.plan_site import build_start
from basstler.plan_site.hub import HubFileKey, PlanHub, SiteAddress
from basstler.plan_site.site_repository import PlanSiteCommand
from basstler.recommender.locations import RecommenderProjectLocation
from basstler.text_file import TextFile

from basstler_testing.constants.environment import (
    FileMode,
    InterpreterName,
    InterpreterStubVariable,
    PullRequestStubVariable,
    SearchPathVariable,
)
from basstler_testing.constants.notes import ScratchBranch
from basstler_testing.constants.paths import (
    DatasetLocation,
    PersonalNotesPath,
    PriorityPolicyFile,
)
from basstler_testing.constants.site import SiteRepository, SiteSampleText
from basstler_testing.constants.stack import RemoteName
from basstler_testing.executable_stubs import ExecutableStubDirectory
from basstler_testing.fixture_plans import (
    FixturePlanId,
    ForeignItemId,
    dataset_plan_repository,
    foreign_reference,
)
from basstler_testing.plan.concurrent_edits import (
    FIRST_ITEM,
    PLAN_IDENTIFIER,
    PLAN_REPOSITORY,
    SECOND_ITEM,
    blocked,
    deferred,
    finished,
    read_version,
    retitled,
    version_with_items,
    without_a_name,
)
from basstler_testing.plan.concurrent_writer import (
    ConcurrentWriterVariable,
    prepare_concurrent_writer,
)
from basstler_testing.plan.deferred_plans import (
    DeferredDependencyPlan,
    deferred_dependency_plan_directory,
)
from basstler_testing.plan_dataset import LandedItemsPlan
from basstler_testing.project_declaration import ProjectDeclaration
from basstler_testing.scratch_repository import (
    SCRATCH_IDENTITY,
    IdentitySample,
    ScratchRepository,
)


class DatasetPlan(StrEnum):
    """
    What the dataset's plans are known by.
    """

    IDENTIFIER = "test-plan"
    """
    The ``id`` :attr:`DatasetLocation.PLAN` carries, and so the plan id it is saved
    under.
    """


@pytest.fixture
def save_plan_repository(scratch_repository: ScratchRepository) -> ScratchRepository:
    """
    A scratch repository carrying the real save-plan.sh and package, a published notes
    branch, an ``origin`` naming the dataset plan's repository, and stand-ins for
    :mod:`basstler.plan_site.build_start` and :mod:`basstler.plan.merged_items`'s
    command, which finds no pull request merged.

    :param scratch_repository: The initialized scratch repository and notes remote.
    :return: The same repository, ready to run save-plan.sh against.
    """
    scratch_repository.install_hook_scripts(
        PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.name,
        PlanPluginLocation.PLAN_SAVING_SCRIPT.name,
    )
    scratch_repository.install_package()
    scratch_repository.replace_package_module(
        module=build_start, stand_in=DatasetLocation.BUILD_START_STUB
    )
    scratch_repository.replace_package_module(
        module=basstler.github, stand_in=DatasetLocation.PULL_REQUEST_SOURCE_RECORDING
    )
    scratch_repository.write(relative_path="README.md", content="scratch repo\n")
    scratch_repository.commit_everything(message="initial commit")
    scratch_repository.publish_notes_branch(
        files={ProjectLocation.PERSONAL_NOTES / "placeholder.md": "notes\n"}
    )
    scratch_repository.resolve_notes_remote_to()
    scratch_repository.serve_origin_as(clone_url=dataset_plan_repository().clone_url)
    return scratch_repository


def run_save_plan(
    repository: ScratchRepository, *arguments: str
) -> subprocess.CompletedProcess[str]:
    """
    Run the scratch layout's save-plan.sh with *arguments*.

    :param repository: A fixture-built scratch repository.
    :param arguments: CLI arguments to pass to save-plan.sh.
    :return: The finished subprocess.
    """
    return repository.run_hook_script(
        *arguments, script_name=PlanPluginLocation.PLAN_SAVING_SCRIPT.name
    )


# %% the dependencies it needs before it can read a manifest


UNINSTALLABLE_REQUIREMENT = "basstler-no-such-distribution>=1"
"""
A distribution nothing can have installed, so the refusal cannot pass by accident.
"""


def declaration_file(repository: ScratchRepository) -> Path:
    """
    :param repository: A fixture-built scratch repository.
    :return: Where its scratch checkout declares the package's requirements.
    """
    return repository.package_declaration


def test_refuses_when_a_declared_dependency_is_not_installed(
    save_plan_repository: ScratchRepository,
):
    """
    The declaration answers this rather than an import of one name, so the refusal names
    everything the tooling is short of and what to run - not a traceback from whichever
    module happens to be imported first.
    """
    declaration_file(save_plan_repository).write_text(
        ProjectDeclaration(
            name=ProjectDeclaration.from_this_package().name,
            dependencies=(UNINSTALLABLE_REQUIREMENT,),
        ).to_toml(),
        encoding="utf-8",
    )

    result = run_save_plan(save_plan_repository, DatasetPlan.IDENTIFIER)

    assert result.returncode == 1
    assert UNINSTALLABLE_REQUIREMENT in result.stderr
    assert save_plan_repository.install_command() in result.stderr


def test_refuses_when_the_declaration_cannot_be_read(
    save_plan_repository: ScratchRepository,
):
    """
    A declaration the lookup cannot parse says nothing about what is installed, so it
    stops the save rather than reading as nothing missing.
    """
    declaration_file(save_plan_repository).write_text(
        "this is not toml\n", encoding="utf-8"
    )

    result = run_save_plan(save_plan_repository, DatasetPlan.IDENTIFIER)

    assert result.returncode == 1
    assert str(declaration_file(save_plan_repository)) in result.stderr


# %% the manifest it saves


def test_refuses_a_manifest_the_plan_site_would_reject(
    save_plan_repository: ScratchRepository,
):
    """
    Nothing reaches the notes branch that the plan site could not then be built from.
    """
    manifest_path = save_plan_repository.write(
        relative_path=PlanDocument.MANIFEST,
        content=DatasetLocation.PLAN_WITH_UNKNOWN_STATUS.read_text(encoding="utf-8"),
    )
    roadmap_path = save_plan_repository.write(
        relative_path=PlanDocument.ROADMAP,
        content=DatasetLocation.ROADMAP.read_text(encoding="utf-8"),
    )

    result = run_save_plan(
        save_plan_repository,
        DatasetPlan.IDENTIFIER,
        PlanSavingOption.MANIFEST,
        str(manifest_path),
        PlanSavingOption.ROADMAP,
        str(roadmap_path),
    )

    assert result.returncode == 1
    verify_checkout = save_plan_repository.clone_notes_branch(
        destination=save_plan_repository.project_root.parent / "verify-checkout"
    )
    assert not (
        verify_checkout / ProjectLocation.PLANS / DatasetPlan.IDENTIFIER
    ).exists()


def save_dataset_plan(
    repository: ScratchRepository,
) -> subprocess.CompletedProcess[str]:
    """
    Run save-plan.sh on the dataset plan.

    :return: The finished hook.
    """
    return save_from_files(
        repository, DatasetLocation.PLAN.value, DatasetLocation.ROADMAP.value
    )


def test_saves_a_plan_to_notes_in_a_separate_repository(
    save_plan_repository: ScratchRepository,
):
    """
    Notes kept in a repository of their own take the plan of the project they are for.
    """
    save_plan_repository.serve_notes_remote_as(
        clone_url=Repository(owner="notes-owner", name="project-notes").clone_url
    )

    result = save_dataset_plan(save_plan_repository)

    assert result.returncode == 0, result.stderr
    assert (
        saved_plan_directory(save_plan_repository, DatasetPlan.IDENTIFIER)
        / PlanDocument.MANIFEST
    ).exists()


def test_refuses_to_save_to_a_notes_repository_this_session_cannot_reach(
    save_plan_repository: ScratchRepository,
):
    """
    A notes repository the session cannot reach is reported, with how to attach it,
    before anything is pushed.
    """
    save_plan_repository.replace_package_module(
        module=access, stand_in=DatasetLocation.NOTES_ACCESS_STUB
    )

    result = save_dataset_plan(save_plan_repository)

    assert result.returncode == 1
    assert access.__name__ in result.stderr.splitlines()
    assert not saved_plan_directory(
        save_plan_repository, DatasetPlan.IDENTIFIER
    ).exists()


def test_refuses_a_plan_for_another_repository(
    save_plan_repository: ScratchRepository,
):
    """
    A plan is saved only from a checkout of the repository its work is for, so a save
    from any other checkout is refused before anything is pushed.
    """
    checkout_repository = Repository(owner="another-owner", name="another-repository")
    save_plan_repository.serve_origin_as(clone_url=checkout_repository.clone_url)

    result = save_dataset_plan(save_plan_repository)

    assert result.returncode == 1
    assert (
        PlanInAnotherRepository(
            plan_identifier=DatasetPlan.IDENTIFIER.value,
            default_repository=dataset_plan_repository(),
            checkout_repository=checkout_repository,
        ).error_message()
        in result.stderr
    )
    assert not saved_plan_directory(
        save_plan_repository, DatasetPlan.IDENTIFIER
    ).exists()


def test_refuses_an_origin_naming_no_repository(
    save_plan_repository: ScratchRepository,
):
    """
    An ``origin`` that is a bare path names no repository to compare the plan against,
    so nothing is saved.
    """
    save_plan_repository.run_git(
        GitSubcommand.REMOTE,
        RemoteAction.SET_URL,
        RemoteName.ORIGIN,
        str(save_plan_repository.work_remote_path),
    )

    result = save_dataset_plan(save_plan_repository)

    assert result.returncode == 1
    assert not saved_plan_directory(
        save_plan_repository, DatasetPlan.IDENTIFIER
    ).exists()


def test_saves_a_plan_from_a_checkout_of_its_own_repository(
    save_plan_repository: ScratchRepository,
):
    """
    A checkout of the plan's own repository takes the save.
    """
    result = save_dataset_plan(save_plan_repository)

    assert result.returncode == 0, result.stderr
    assert (
        saved_plan_directory(save_plan_repository, DatasetPlan.IDENTIFIER)
        / PlanDocument.MANIFEST
    ).exists()


def save_depending_on(
    repository: ScratchRepository, dependency_text: str
) -> subprocess.CompletedProcess[str]:
    """
    Publish the fixture's other plan to the notes branch, then save the dataset plan
    with its item depending on *dependency_text*.

    :param repository: A fixture-built scratch repository.
    :param dependency_text: The one entry of the saved item's ``depends_on``.
    :return: The finished hook.
    """
    other_plan_manifest = (
        DatasetLocation.PLANS.value / FixturePlanId.OTHER / PlanDocument.MANIFEST
    )
    repository.update_notes_branch_file(
        relative_path=ProjectLocation.PLANS
        / FixturePlanId.OTHER
        / PlanDocument.MANIFEST,
        content=other_plan_manifest.read_text(encoding="utf-8"),
    )
    manifest = yaml.safe_load(DatasetLocation.PLAN.read_text(encoding="utf-8"))
    manifest[ManifestKey.ITEMS.key][0][ManifestKey.DEPENDS_ON.key] = [dependency_text]
    manifest_path = repository.write(
        relative_path=PlanDocument.MANIFEST, content=yaml.safe_dump(manifest)
    )
    roadmap_path = repository.write(
        relative_path=PlanDocument.ROADMAP,
        content=DatasetLocation.ROADMAP_OF_STANDING_RULES.read_text(encoding="utf-8"),
    )
    return run_save_plan(
        repository,
        DatasetPlan.IDENTIFIER,
        PlanSavingOption.MANIFEST,
        str(manifest_path),
        PlanSavingOption.ROADMAP,
        str(roadmap_path),
    )


def test_saves_a_manifest_naming_an_item_of_a_plan_on_the_notes_branch(
    save_plan_repository: ScratchRepository,
):
    """Saves a manifest naming an item of a plan on the notes branch."""
    result = save_depending_on(
        save_plan_repository, foreign_reference(ForeignItemId.READY)
    )

    assert result.returncode == 0, result.stderr
    assert saved_plan_directory(save_plan_repository, DatasetPlan.IDENTIFIER).exists()


def test_refuses_a_manifest_naming_a_plan_the_notes_branch_lacks(
    save_plan_repository: ScratchRepository,
):
    """Refuses a manifest naming a plan the notes branch lacks."""
    result = save_depending_on(
        save_plan_repository,
        foreign_reference(ForeignItemId.READY, FixturePlanId.ABSENT),
    )

    assert result.returncode == 1
    assert not saved_plan_directory(
        save_plan_repository, DatasetPlan.IDENTIFIER
    ).exists()


# %% --manifest/--roadmap pairing


def test_manifest_without_roadmap_fails(save_plan_repository: ScratchRepository):
    """Manifest without roadmap fails."""
    manifest_path = save_plan_repository.write(
        relative_path=PlanDocument.MANIFEST,
        content=DatasetLocation.PLAN.read_text(encoding="utf-8"),
    )
    result = run_save_plan(
        save_plan_repository,
        DatasetPlan.IDENTIFIER,
        PlanSavingOption.MANIFEST,
        str(manifest_path),
    )
    assert result.returncode == 1
    assert result.stderr == (
        "--manifest was given without --roadmap - they must be passed together.\n"
    )


def test_roadmap_without_manifest_fails(save_plan_repository: ScratchRepository):
    """Roadmap without manifest fails."""
    roadmap_path = save_plan_repository.write(
        relative_path=PlanDocument.ROADMAP,
        content=DatasetLocation.ROADMAP.read_text(encoding="utf-8"),
    )
    result = run_save_plan(
        save_plan_repository,
        DatasetPlan.IDENTIFIER,
        PlanSavingOption.ROADMAP,
        str(roadmap_path),
    )
    assert result.returncode == 1
    assert result.stderr == (
        "--roadmap was given without --manifest - they must be passed together.\n"
    )


# %% CLAUDE.local.md marker-block extraction


def test_saves_the_manifest_and_roadmap_extracted_from_claude_local_md_markers(
    save_plan_repository: ScratchRepository,
):
    """Saves the manifest and roadmap extracted from claude local md markers."""
    save_plan_repository.write(
        relative_path=PersonalNotesPath.LOCAL_INSTRUCTIONS.value,
        content=f"<!-- BEGIN-PLAN-MANIFEST: {DatasetPlan.IDENTIFIER} -->\n"
        f"{DatasetLocation.PLAN.read_text(encoding='utf-8')}"
        "<!-- END-PLAN-MANIFEST -->\n"
        f"<!-- BEGIN-PLAN-ROADMAP: {DatasetPlan.IDENTIFIER} -->\n"
        f"{DatasetLocation.ROADMAP.read_text(encoding='utf-8')}"
        "<!-- END-PLAN-ROADMAP -->\n",
    )

    result = run_save_plan(save_plan_repository, DatasetPlan.IDENTIFIER)
    assert result.returncode == 0, result.stderr
    assert f"Saved plan '{DatasetPlan.IDENTIFIER}'" in result.stdout
    assert str(save_plan_repository.notes_remote_path) in result.stdout

    verify_checkout = save_plan_repository.clone_notes_branch(
        destination=save_plan_repository.project_root.parent / "verify-checkout"
    )
    plan_directory = verify_checkout / ProjectLocation.PLANS / DatasetPlan.IDENTIFIER
    saved_manifest = (plan_directory / PlanDocument.MANIFEST).read_text(
        encoding="utf-8"
    )
    saved_roadmap = (plan_directory / PlanDocument.ROADMAP).read_text(encoding="utf-8")
    assert saved_manifest == DatasetLocation.PLAN.read_text(encoding="utf-8")
    assert saved_roadmap == DatasetLocation.ROADMAP.read_text(encoding="utf-8")

    branch_index = (verify_checkout / PersonalNotesPath.BRANCH_INDEX).read_text(
        encoding="utf-8"
    )
    assert branch_index == f"item-a-branch\t{DatasetPlan.IDENTIFIER}\n"


def write_plan_sections(
    repository: ScratchRepository,
    manifest: Path = DatasetLocation.PLAN.value,
    roadmap: Path = DatasetLocation.ROADMAP.value,
) -> None:
    """
    Write a plan's manifest and roadmap sections into the project's ``CLAUDE.local.md``.

    :param repository: A fixture-built scratch repository.
    :param manifest: The file holding the plan's manifest.
    :param roadmap: The file holding its roadmap.
    """
    plan_identifier = PlanManifest.from_file(path=manifest).identifier
    repository.write(
        relative_path=PersonalNotesPath.LOCAL_INSTRUCTIONS.value,
        content=f"<!-- BEGIN-PLAN-MANIFEST: {plan_identifier} -->\n"
        f"{TextFile(path=manifest).read()}"
        "<!-- END-PLAN-MANIFEST -->\n"
        f"<!-- BEGIN-PLAN-ROADMAP: {plan_identifier} -->\n"
        f"{TextFile(path=roadmap).read()}"
        "<!-- END-PLAN-ROADMAP -->\n",
    )


def test_a_save_does_not_take_the_plan_of_a_branch_equal_only_as_a_number(
    save_plan_repository: ScratchRepository,
):
    """
    A save on ``7.30`` that names no plan is refused when only ``7.3`` is tracked.
    """
    save_plan_repository.update_notes_branch_file(
        relative_path=PersonalNotesPath.BRANCH_INDEX.value,
        content=f"7.3\t{DatasetPlan.IDENTIFIER}\n",
    )
    write_plan_sections(save_plan_repository)
    save_plan_repository.run_git(
        GitSubcommand.CHECKOUT, GitOption.QUIET, GitOption.NEW_BRANCH, "7.30"
    )

    result = run_save_plan(save_plan_repository)

    assert result.returncode == 1
    assert not saved_plan_directory(
        save_plan_repository, DatasetPlan.IDENTIFIER
    ).exists()


def test_missing_marker_pair_fails_with_a_clear_message(
    save_plan_repository: ScratchRepository,
):
    """Missing marker pair fails with a clear message."""
    save_plan_repository.write(
        relative_path=PersonalNotesPath.LOCAL_INSTRUCTIONS.value,
        content="no markers here\n",
    )
    result = run_save_plan(save_plan_repository, DatasetPlan.IDENTIFIER)
    assert result.returncode == 1
    assert result.stderr.startswith(
        "CLAUDE.local.md has no plan-manifest/plan-roadmap section to extract.\n"
    )


# %% the size gate


def save_from_files(
    repository: ScratchRepository, manifest: Path, roadmap: Path
) -> subprocess.CompletedProcess[str]:
    """
    Run save-plan.sh on a manifest and roadmap read from files.

    :return: The finished hook.
    """
    return run_save_plan(repository, *save_from_files_arguments(manifest, roadmap))


def save_from_files_arguments(manifest: Path, roadmap: Path) -> list[str]:
    """
    :return: The arguments saving a manifest and roadmap read from files.
    """
    return [
        PlanManifest.from_file(path=manifest).identifier,
        PlanSavingOption.MANIFEST,
        str(manifest),
        PlanSavingOption.ROADMAP,
        str(roadmap),
    ]


def saved_plan_directory(repository: ScratchRepository, plan_identifier: str) -> Path:
    """
    :return: The plan's directory in a fresh clone of the notes branch.
    """
    checkout = repository.clone_notes_branch(
        destination=repository.project_root.parent / "verify"
    )
    return checkout / ProjectLocation.PLANS / plan_identifier


def test_a_save_from_a_fresh_clone_is_committed_as_the_recorded_identity(
    save_plan_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
):
    """
    The container's own identity is nobody's, so the one the notes record is taken.
    """
    save_plan_repository.record_git_identity(identity=IdentitySample.OWNER.value)
    for name, value in save_plan_repository.leave_identity_to_the_computer().items():
        monkeypatch.setenv(name, value)
    assert SCRATCH_IDENTITY in save_plan_repository.latest_notes_commit()

    result = save_dataset_plan(save_plan_repository)

    assert result.returncode == 0, result.stderr
    assert (
        save_plan_repository.latest_notes_commit() == (IdentitySample.OWNER.value,) * 2
    )
    assert save_plan_repository.local_git_identity() is None


def test_a_save_from_a_fresh_clone_goes_on_where_no_identity_is_recorded(
    save_plan_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
):
    """
    Nothing is recorded to take, so git decides as for any commit.
    """
    for name, value in save_plan_repository.leave_identity_to_the_computer().items():
        monkeypatch.setenv(name, value)
    assert SCRATCH_IDENTITY in save_plan_repository.latest_notes_commit()

    result = save_dataset_plan(save_plan_repository)

    assert result.returncode == 0, result.stderr
    assert (
        save_plan_repository.latest_notes_commit()
        == (IdentitySample.COMPUTER.value,) * 2
    )


def test_a_save_drops_the_landed_items(save_plan_repository: ScratchRepository):
    """A save drops the landed items."""
    result = save_from_files(
        save_plan_repository,
        DatasetLocation.PLAN_WITH_LANDED_ITEMS,
        DatasetLocation.ROADMAP_OF_STANDING_RULES,
    )
    assert result.returncode == 0, result.stderr
    manifest = PlanManifest.from_file(path=DatasetLocation.PLAN_WITH_LANDED_ITEMS)
    saved = PlanManifest.from_file(
        path=saved_plan_directory(save_plan_repository, manifest.identifier)
        / PlanDocument.MANIFEST
    )
    assert saved == manifest.without_landed_items()


def test_saving_the_same_plan_again_counts_its_landed_items_once(
    save_plan_repository: ScratchRepository,
):
    """
    The items landed once, however often the session saves the files that hold them.
    """
    files = (
        DatasetLocation.PLAN_WITH_LANDED_ITEMS,
        DatasetLocation.ROADMAP_OF_STANDING_RULES,
    )
    first = save_from_files(save_plan_repository, *files)

    again = save_from_files(save_plan_repository, *files)

    assert (first.returncode, again.returncode) == (0, 0), first.stderr + again.stderr
    manifest = PlanManifest.from_file(path=DatasetLocation.PLAN_WITH_LANDED_ITEMS)
    saved = PlanManifest.from_file(
        path=saved_plan_directory(save_plan_repository, manifest.identifier)
        / PlanDocument.MANIFEST
    )
    assert saved == manifest.without_landed_items()


def test_a_save_drops_an_item_github_reports_merged(
    save_plan_repository: ScratchRepository,
):
    """
    A save records an item done whose pull request merged, and so drops it.
    """
    plan = LandedItemsPlan.read()
    in_progress = plan.item_with_status(status=ItemStatus.IN_PROGRESS)

    result = save_plan_repository.run_hook_script(
        *save_from_files_arguments(
            DatasetLocation.PLAN_WITH_LANDED_ITEMS,
            DatasetLocation.ROADMAP_OF_STANDING_RULES,
        ),
        **{
            PullRequestStubVariable.RECORDING: DatasetLocation.IN_PROGRESS_ITEM_MERGED.as_posix()
        },
        script_name=PlanPluginLocation.PLAN_SAVING_SCRIPT.name,
    )

    assert result.returncode == 0, result.stderr
    saved = PlanManifest.from_file(
        path=saved_plan_directory(save_plan_repository, plan.manifest.identifier)
        / PlanDocument.MANIFEST
    )
    assert (
        saved
        == plan.manifest.mark_items_done(
            identifiers={in_progress.identifier}
        ).without_landed_items()
    )


def test_saves_of_the_same_plan_sections_count_a_merged_item_once(
    save_plan_repository: ScratchRepository,
):
    """
    A session's ``CLAUDE.local.md`` goes on holding the items its first save dropped.
    """
    plan = LandedItemsPlan.read()
    in_progress = plan.item_with_status(status=ItemStatus.IN_PROGRESS)
    write_plan_sections(
        save_plan_repository,
        manifest=DatasetLocation.PLAN_WITH_LANDED_ITEMS,
        roadmap=DatasetLocation.ROADMAP_OF_STANDING_RULES,
    )

    saves = [
        save_plan_repository.run_hook_script(
            plan.manifest.identifier,
            **{
                PullRequestStubVariable.RECORDING: DatasetLocation.IN_PROGRESS_ITEM_MERGED.as_posix()
            },
            script_name=PlanPluginLocation.PLAN_SAVING_SCRIPT.name,
        )
        for _ in range(3)
    ]

    assert [save.returncode for save in saves] == [0, 0, 0], saves[-1].stderr
    saved = PlanManifest.from_file(
        path=saved_plan_directory(save_plan_repository, plan.manifest.identifier)
        / PlanDocument.MANIFEST
    )
    assert (
        saved
        == plan.manifest.mark_items_done(
            identifiers={in_progress.identifier}
        ).without_landed_items()
    )


def test_a_save_whose_pull_requests_could_not_be_read_saves_the_plan_unchanged(
    save_plan_repository: ScratchRepository, tmp_path: Path
):
    """
    A save whose pull requests cannot be read still saves what the session wrote.
    """
    plan = LandedItemsPlan.read()

    result = save_plan_repository.run_hook_script(
        *save_from_files_arguments(
            DatasetLocation.PLAN_WITH_LANDED_ITEMS,
            DatasetLocation.ROADMAP_OF_STANDING_RULES,
        ),
        **{PullRequestStubVariable.RECORDING: str(tmp_path / "no-recording.json")},
        script_name=PlanPluginLocation.PLAN_SAVING_SCRIPT.name,
    )

    assert result.returncode == 0, result.stderr
    saved = PlanManifest.from_file(
        path=saved_plan_directory(save_plan_repository, plan.manifest.identifier)
        / PlanDocument.MANIFEST
    )
    assert saved == plan.manifest.without_landed_items()


def test_a_save_prints_the_plan_s_page_on_the_plan_site(
    save_plan_repository: ScratchRepository,
):
    """
    A save names the page the plan site publishes the plan on.
    """
    save_plan_repository.serve_notes_remote_as(
        clone_url=SiteRepository.NOTES.value.clone_url
    )
    save_plan_repository.update_notes_branch_file(
        relative_path=SiteProjectLocation.PLAN_HUB,
        content=PlanHub(
            registry=str(SiteRepository.NOTES.value),
            site_url=SiteSampleText.SITE_URL.value,
        ).to_text(),
    )

    result = save_from_files(
        save_plan_repository,
        DatasetLocation.PLAN,
        DatasetLocation.ROADMAP_OF_STANDING_RULES,
    )

    assert result.returncode == 0, result.stderr
    page_url = SiteAddress(site_url=SiteSampleText.SITE_URL.value).plan_url(
        repository=SiteRepository.NOTES.value, plan_identifier=DatasetPlan.IDENTIFIER
    )
    assert result.stdout.splitlines()[-1].endswith(page_url)


# %% naming the items a deferred item never unblocks


def test_a_save_names_the_items_depending_on_a_deferred_item(
    save_plan_repository: ScratchRepository,
):
    """
    A save names the plan's own items and other plans' items that depend on a deferred
    item, as the plans stand on the notes branch once saved.
    """
    waiting = DeferredDependencyPlan.WAITING
    save_plan_repository.update_notes_branch_file(
        relative_path=ProjectLocation.PLANS / waiting / PlanDocument.MANIFEST,
        content=TextFile(path=waiting.manifest).read(),
    )
    deferring = DeferredDependencyPlan.DEFERRING

    result = save_from_files(
        save_plan_repository,
        deferring.manifest,
        DatasetLocation.ROADMAP_OF_STANDING_RULES,
    )

    assert result.returncode == 0, result.stderr
    report = DeferredDependencyReport(
        plan=deferring.plan, plan_directory=deferred_dependency_plan_directory()
    )
    assert report.text in result.stdout


def test_a_save_starts_the_plan_site_build(save_plan_repository: ScratchRepository):
    """
    A save to a repository the plan site lists starts the site's build itself.
    """
    save_plan_repository.update_notes_branch_file(
        relative_path=SiteProjectLocation.PLAN_HUB,
        content=PlanHub(
            registry=str(SiteRepository.NOTES.value),
            site_url=SiteSampleText.SITE_URL.value,
        ).to_text(),
    )

    result = save_from_files(
        save_plan_repository,
        DatasetLocation.PLAN,
        DatasetLocation.ROADMAP_OF_STANDING_RULES,
    )

    assert result.returncode == 0, result.stderr
    assert build_start.__name__ in result.stdout.splitlines()


def test_a_save_names_the_command_that_starts_a_build_that_failed(
    save_plan_repository: ScratchRepository,
):
    """
    Saving again starts no build, as it has no changes, so the save names what does.
    """
    save_plan_repository.replace_package_module(
        module=build_start, stand_in=DatasetLocation.FAILING_BUILD_START_STUB
    )
    save_plan_repository.update_notes_branch_file(
        relative_path=SiteProjectLocation.PLAN_HUB,
        content=PlanHub(
            registry=str(SiteRepository.NOTES.value),
            site_url=SiteSampleText.SITE_URL.value,
        ).to_text(),
    )

    result = save_from_files(
        save_plan_repository,
        DatasetLocation.PLAN,
        DatasetLocation.ROADMAP_OF_STANDING_RULES,
    )

    assert result.returncode == 0, result.stderr
    assert PlanSiteCommand.BUILD_START in result.stdout


def test_a_save_reports_a_failed_page_lookup_as_a_failure_not_as_no_site(
    save_plan_repository: ScratchRepository,
):
    """
    A hub file that names a site but cannot be loaded makes the page lookup fail; the
    save then names the site it could not look the page up on and passes the lookup's
    error on, rather than saying no site lists the repository.
    """
    save_plan_repository.update_notes_branch_file(
        relative_path=SiteProjectLocation.PLAN_HUB,
        content=yaml.safe_dump(
            {HubFileKey.SITE_URL.value: SiteSampleText.SITE_URL.value}
        ),
    )

    result = save_from_files(
        save_plan_repository,
        DatasetLocation.PLAN,
        DatasetLocation.ROADMAP_OF_STANDING_RULES,
    )

    assert result.returncode == 0, result.stderr
    assert SiteSampleText.SITE_URL.value in result.stdout.splitlines()[-1]
    assert KeyError.__name__ in result.stderr


def test_a_save_warns_of_a_focus_the_notes_policy_does_not_declare(
    save_plan_repository: ScratchRepository,
):
    """
    The notes branch holds a priority policy; the plan serves an area it does not
    declare, which the save names and saves all the same.
    """
    save_plan_repository.update_notes_branch_file(
        relative_path=RecommenderProjectLocation.PRIORITY_POLICY,
        content=TextFile(path=PriorityPolicyFile.EVERY_SECTION.value).read(),
    )
    plan = PlanManifest.from_file(path=DatasetLocation.PLAN_WITH_UNDECLARED_FOCUS.value)
    undeclared = UnknownManifestValue(
        key=ManifestKey.FOCUS,
        value=plan.content[ManifestKey.FOCUS.key][0],
        item_identifier=None,
    )

    result = save_from_files(
        save_plan_repository,
        DatasetLocation.PLAN_WITH_UNDECLARED_FOCUS,
        DatasetLocation.ROADMAP_OF_STANDING_RULES,
    )

    assert result.returncode == 0, result.stderr
    assert (
        f"{plan.identifier}: {undeclared.error_message()}" in result.stderr.splitlines()
    )
    saved = PlanManifest.from_file(
        path=saved_plan_directory(save_plan_repository, plan.identifier)
        / PlanDocument.MANIFEST
    )
    assert saved.content[ManifestKey.FOCUS.key] == plan.content[ManifestKey.FOCUS.key]


def test_a_save_to_notes_without_a_policy_checks_no_focus(
    save_plan_repository: ScratchRepository,
):
    """
    With no policy on the notes branch nothing declares focus areas, so none is named.
    """
    plan = PlanManifest.from_file(path=DatasetLocation.PLAN_WITH_UNDECLARED_FOCUS.value)
    undeclared = UnknownManifestValue(
        key=ManifestKey.FOCUS,
        value=plan.content[ManifestKey.FOCUS.key][0],
        item_identifier=None,
    )

    result = save_from_files(
        save_plan_repository,
        DatasetLocation.PLAN_WITH_UNDECLARED_FOCUS,
        DatasetLocation.ROADMAP_OF_STANDING_RULES,
    )

    assert result.returncode == 0, result.stderr
    assert undeclared.error_message() not in result.stderr


def test_a_plan_with_every_item_landed_is_removed(
    save_plan_repository: ScratchRepository,
):
    """A plan with every item landed is removed."""
    plan_identifier = PlanManifest.from_file(
        path=DatasetLocation.PLAN_ALL_LANDED
    ).identifier
    plan_directory = ProjectLocation.PLANS / plan_identifier
    save_plan_repository.update_notes_branch_file(
        relative_path=plan_directory / PlanDocument.MANIFEST,
        content=DatasetLocation.PLAN_ALL_LANDED.read_text(encoding="utf-8"),
    )
    save_plan_repository.update_notes_branch_file(
        relative_path=plan_directory / PlanDocument.ROADMAP,
        content=DatasetLocation.ROADMAP_OF_STANDING_RULES.read_text(encoding="utf-8"),
    )

    result = save_from_files(
        save_plan_repository,
        DatasetLocation.PLAN_ALL_LANDED,
        DatasetLocation.ROADMAP_OF_STANDING_RULES,
    )

    assert result.returncode == 0, result.stderr
    assert not saved_plan_directory(save_plan_repository, plan_identifier).exists()


def test_a_plan_whose_last_item_was_taken_out_is_not_said_to_have_landed(
    save_plan_repository: ScratchRepository, tmp_path: Path
):
    """
    A plan is removed with its last item, whether that landed or was dropped.
    """
    saved = save_from_files(
        save_plan_repository,
        DatasetLocation.PLAN_WITH_LANDED_ITEMS,
        DatasetLocation.ROADMAP_OF_STANDING_RULES,
    )
    assert saved.returncode == 0, saved.stderr
    manifest = PlanManifest.from_file(path=DatasetLocation.PLAN_WITH_LANDED_ITEMS)
    without_items = tmp_path / PlanDocument.MANIFEST
    PlanManifest(content={**manifest.content, ManifestKey.ITEMS.key: []}).write(
        path=without_items
    )

    result = save_from_files(
        save_plan_repository, without_items, DatasetLocation.ROADMAP_OF_STANDING_RULES
    )

    assert result.returncode == 0, result.stderr
    assert not saved_plan_directory(save_plan_repository, manifest.identifier).exists()
    assert "landed" not in result.stdout


def test_a_roadmap_with_a_dated_section_is_refused(
    save_plan_repository: ScratchRepository,
):
    """A roadmap with a dated section is refused."""
    result = save_from_files(
        save_plan_repository,
        DatasetLocation.PLAN_WITH_LANDED_ITEMS,
        DatasetLocation.ROADMAP_WITH_DATED_SECTION,
    )
    assert result.returncode == 1
    assert not saved_plan_directory(
        save_plan_repository,
        PlanManifest.from_file(path=DatasetLocation.PLAN_WITH_LANDED_ITEMS).identifier,
    ).exists()


# %% a plan saved with an item that has neither an id nor a branch


def publish_and_save(
    repository: ScratchRepository, saved: PlanVersion, session: PlanVersion
) -> subprocess.CompletedProcess[str]:
    """
    :param repository: A fixture-built scratch repository.
    :param saved: The fixture plan as the notes branch already holds it.
    :param session: The plan as the session wrote it.
    :return: The finished save of *session*.
    """
    for document, text in (
        (PlanDocument.MANIFEST, saved.manifest_text),
        (PlanDocument.ROADMAP, saved.roadmap_text),
    ):
        repository.update_notes_branch_file(
            relative_path=plan_path(document), content=text
        )
    return save_version(repository, session)


def test_a_plan_saved_with_a_nameless_item_is_refused_until_the_item_is_named(
    save_plan_repository: ScratchRepository,
):
    """
    Saving such a plan again, even unchanged, names the item and the way out.
    """
    first, second = read_version().items_by_identifier.values()
    saved = version_with_items([first, without_a_name(second)])

    result = publish_and_save(save_plan_repository, saved, saved)

    problem = ItemWithoutIdentifier(
        plan_identifier=PLAN_IDENTIFIER,
        position=2,
        title=second[ManifestKey.TITLE.key],
    )
    assert result.returncode == 1
    assert problem.error_message() in result.stderr
    assert problem.suggest_correction() in result.stderr


@pytest.mark.parametrize("is_removed", [False, True])
def test_a_plan_saved_with_a_nameless_item_is_saved_once_the_item_is_named_or_removed(
    save_plan_repository: ScratchRepository, is_removed: bool
):
    """
    What the refusal of such a plan suggests, or removing the item, ends the refusal.
    """
    first, second = read_version().items_by_identifier.values()
    named = {**second, ManifestKey.KIND.key: WorkKind.FEATURE.value}
    saved = version_with_items([first, without_a_name(named)])
    session = version_with_items([first] if is_removed else [first, named])

    result = publish_and_save(save_plan_repository, saved, session)

    assert result.returncode == 0, result.stderr
    published = published_version(save_plan_repository)
    assert published.manifest_content == session.manifest_content


# %% saving alongside another writer


def notes_branch_tip(repository: ScratchRepository) -> str:
    """
    :param repository: A fixture-built scratch repository.
    :return: The commit the notes remote's notes branch points at.
    """
    listing = repository.run_git(
        RemoteSubcommand.LIST_REMOTE,
        str(repository.notes_remote_path),
        ScratchBranch.PERSONAL_NOTES,
    )
    return listing.stdout.split()[0]


def plan_path(document: PlanDocument) -> str:
    """
    :return: Where the fixture plan keeps *document* on the notes branch.
    """
    return document.path_within_notes_branch(plan_identifier=PLAN_IDENTIFIER)


@pytest.fixture
def plan_read_at(save_plan_repository: ScratchRepository) -> str:
    """
    Publish the fixture plan, as the session then reads it.

    :param save_plan_repository: A fixture-built scratch repository.
    :return: The notes-branch commit the session read the plan at.
    """
    version = read_version()
    save_plan_repository.update_notes_branch_file(
        relative_path=plan_path(PlanDocument.MANIFEST), content=version.manifest_text
    )
    save_plan_repository.update_notes_branch_file(
        relative_path=plan_path(PlanDocument.ROADMAP), content=version.roadmap_text
    )
    return notes_branch_tip(save_plan_repository)


def save_arguments(
    repository: ScratchRepository, version: PlanVersion, *options: str
) -> tuple[str, ...]:
    """
    Write *version* of the fixture plan to files for save-plan.sh to read, with the
    clone's ``origin`` naming the repository the plan is for.

    :param repository: A fixture-built scratch repository.
    :param version: The plan as the session wrote it.
    :param options: Further options to pass.
    :return: The arguments that save it.
    """
    repository.serve_origin_as(clone_url=PLAN_REPOSITORY.clone_url)
    directory = repository.project_root / "session-plan"
    version.write(directory=directory)
    return (
        PLAN_IDENTIFIER,
        PlanSavingOption.MANIFEST,
        str(directory / PlanDocument.MANIFEST),
        PlanSavingOption.ROADMAP,
        str(directory / PlanDocument.ROADMAP),
        *options,
    )


def save_version(
    repository: ScratchRepository, version: PlanVersion, *options: str
) -> subprocess.CompletedProcess[str]:
    """
    Save *version* of the fixture plan with save-plan.sh.

    :param repository: A fixture-built scratch repository.
    :param version: The plan as the session wrote it.
    :param options: Further options to pass.
    :return: The finished hook.
    """
    return run_save_plan(repository, *save_arguments(repository, version, *options))


def published_version(repository: ScratchRepository) -> PlanVersion:
    """
    :return: The fixture plan as the notes remote now holds it.
    """
    return PlanVersion.from_directory(
        directory=saved_plan_directory(repository, PLAN_IDENTIFIER)
    )


def test_a_save_keeps_another_writer_s_edit_to_another_item(
    save_plan_repository: ScratchRepository, plan_read_at: str
):
    """A save keeps another writer s edit to another item."""
    latest = deferred(read_version(), SECOND_ITEM)
    save_plan_repository.update_notes_branch_file(
        relative_path=plan_path(PlanDocument.MANIFEST), content=latest.manifest_text
    )

    result = save_version(
        save_plan_repository,
        blocked(read_version(), FIRST_ITEM),
        PlanSavingOption.READ_AT,
        plan_read_at,
    )

    assert result.returncode == 0, result.stderr
    assert published_version(save_plan_repository) == blocked(latest, FIRST_ITEM)


def test_a_save_refuses_an_item_another_writer_changed_since_the_read(
    save_plan_repository: ScratchRepository, plan_read_at: str
):
    """A save refuses an item another writer changed since the read."""
    latest = deferred(read_version(), FIRST_ITEM)
    save_plan_repository.update_notes_branch_file(
        relative_path=plan_path(PlanDocument.MANIFEST), content=latest.manifest_text
    )

    result = save_version(
        save_plan_repository,
        blocked(read_version(), FIRST_ITEM),
        PlanSavingOption.READ_AT,
        plan_read_at,
    )

    assert result.returncode == ManifestToolsExitCode.CHANGED_SINCE_READ
    assert published_version(save_plan_repository) == latest


def test_a_save_refuses_to_remove_a_plan_changed_since_the_read(
    save_plan_repository: ScratchRepository, plan_read_at: str
):
    """
    Finishing every item exits with the status of a plan changed since it was read,
    when removing the plan would lose what changed.
    """
    latest = retitled(read_version())
    save_plan_repository.update_notes_branch_file(
        relative_path=plan_path(PlanDocument.MANIFEST), content=latest.manifest_text
    )

    result = save_version(
        save_plan_repository,
        finished(read_version()),
        PlanSavingOption.READ_AT,
        plan_read_at,
    )

    assert result.returncode == ManifestToolsExitCode.CHANGED_SINCE_READ
    assert published_version(save_plan_repository) == latest


def test_a_rejected_push_is_retried_onto_the_other_writer_s_save(
    save_plan_repository: ScratchRepository, plan_read_at: str
):
    """A rejected push is retried onto the other writer s save."""
    latest = deferred(read_version(), SECOND_ITEM)
    writer = prepare_concurrent_writer(save_plan_repository, writes=1, version=latest)

    result = save_plan_repository.run_hook_script(
        *save_arguments(
            save_plan_repository,
            blocked(read_version(), FIRST_ITEM),
            PlanSavingOption.READ_AT,
            plan_read_at,
        ),
        **{ConcurrentWriterVariable.CHECKOUT: writer},
        script_name=PlanPluginLocation.PLAN_SAVING_SCRIPT.name,
    )

    assert result.returncode == 0, result.stderr
    assert published_version(save_plan_repository) == blocked(latest, FIRST_ITEM)


def test_a_retried_save_counts_an_item_dropped_before_only_once(
    save_plan_repository: ScratchRepository,
):
    """
    Neither attempt counts the item an earlier save already dropped and counted.
    """
    files = (
        DatasetLocation.PLAN_WITH_LANDED_ITEMS,
        DatasetLocation.ROADMAP_OF_STANDING_RULES,
    )
    first = save_from_files(save_plan_repository, *files)
    writer = prepare_concurrent_writer(save_plan_repository, writes=1)

    retried = save_plan_repository.run_hook_script(
        *save_from_files_arguments(
            DatasetLocation.PLAN_WITH_LANDED_ITEMS,
            DatasetLocation.BRIEF_ROADMAP,
        ),
        **{ConcurrentWriterVariable.CHECKOUT: writer},
        script_name=PlanPluginLocation.PLAN_SAVING_SCRIPT.name,
    )

    assert (first.returncode, retried.returncode) == (0, 0), retried.stderr
    manifest = PlanManifest.from_file(path=DatasetLocation.PLAN_WITH_LANDED_ITEMS)
    saved = PlanManifest.from_file(
        path=saved_plan_directory(save_plan_repository, manifest.identifier)
        / PlanDocument.MANIFEST
    )
    assert saved == manifest.without_landed_items()


def test_a_save_without_its_read_point_still_retries_a_rejected_push(
    save_plan_repository: ScratchRepository, plan_read_at: str
):
    """A save without its read point still retries a rejected push."""
    writer = prepare_concurrent_writer(save_plan_repository, writes=1)
    session = blocked(read_version(), FIRST_ITEM)

    result = save_plan_repository.run_hook_script(
        *save_arguments(save_plan_repository, session),
        **{ConcurrentWriterVariable.CHECKOUT: writer},
        script_name=PlanPluginLocation.PLAN_SAVING_SCRIPT.name,
    )

    assert result.returncode == 0, result.stderr
    assert published_version(save_plan_repository) == session


def test_a_save_stops_after_its_attempts(
    save_plan_repository: ScratchRepository, plan_read_at: str
):
    """A save stops after its attempts."""
    attempts = 2
    writer = prepare_concurrent_writer(save_plan_repository, writes=attempts)

    result = save_plan_repository.run_hook_script(
        *save_arguments(
            save_plan_repository,
            blocked(read_version(), FIRST_ITEM),
            PlanSavingOption.READ_AT,
            plan_read_at,
            PlanSavingOption.ATTEMPTS,
            str(attempts),
        ),
        **{ConcurrentWriterVariable.CHECKOUT: writer},
        script_name=PlanPluginLocation.PLAN_SAVING_SCRIPT.name,
    )

    assert result.returncode == 1
    assert published_version(save_plan_repository) == read_version()


# %% the project's commit hooks


def test_the_projects_commit_hooks_do_not_stop_the_save(
    save_plan_repository: ScratchRepository,
):
    """
    The project's pre-commit checks do not run on the notes branch, which carries none of
    the files they check.
    """
    save_plan_repository.reject_every_commit()

    result = save_dataset_plan(save_plan_repository)

    assert result.returncode == 0, result.stderr
    assert (
        saved_plan_directory(save_plan_repository, DatasetPlan.IDENTIFIER)
        / PlanDocument.MANIFEST
    ).exists()


# %% how often a save starts Python

SAVE_PLAN_PYTHON_STARTS = 5
"""
How many times one save of a plan, taken on its first attempt, runs Python.
"""


def test_a_save_starts_python_exactly_as_often_as_budgeted(
    save_plan_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
):
    """
    Each start-up costs every save and every test that saves a few tenths of a second,
    so a new one fails here rather than slowing them unnoticed.
    """
    interpreter = stub_bin.path / InterpreterName.PYTHON3
    shutil.copy(DatasetLocation.INTERPRETER_LOGGING_ITS_RUNS_STUB, interpreter)
    interpreter.chmod(FileMode.EXECUTABLE)
    run_log = tmp_path / "interpreter-runs"

    result = save_plan_repository.run_hook_script(
        *save_from_files_arguments(
            DatasetLocation.PLAN.value, DatasetLocation.ROADMAP.value
        ),
        **{
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path(),
            InterpreterStubVariable.RUN_LOG: str(run_log),
            InterpreterStubVariable.INTERPRETER: sys.executable,
        },
        script_name=PlanPluginLocation.PLAN_SAVING_SCRIPT.name,
    )

    assert result.returncode == 0, result.stderr
    runs = TextFile(path=run_log).read().splitlines()
    assert len(runs) == SAVE_PLAN_PYTHON_STARTS, runs
