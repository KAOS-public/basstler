"""
Another repository's notes, holding the fixture plans, for the tests of ``depends_on``
entries that reach into them.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import Any

import yaml

from basstler.github.repository import Repository
from basstler.plan.dependencies import ItemReference, PlanDirectory, PlanReference
from basstler.plan.model import ManifestKey, PlanDocument
from basstler.plan.other_repository_plans import NotesBranchPlansReader
from basstler.shell_configuration import PersonalNotesSetting

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.fixture_plans import FixturePlanId, fixture_manifest
from basstler_testing.plan_site.notes_remote import publish_notes

# %% the repositories


class NotesRepository(StrEnum):
    """
    The repositories whose notes the tests read, as ``owner/name``.
    """

    OTHER = "another-owner/other-notes"
    """
    Holds the fixture plans, read live off its notes branch.
    """

    UNREADABLE = "another-owner/unreadable-notes"
    """
    Has no notes branch anywhere, as a repository the token cannot read.
    """

    THIS = "this-owner/this-notes"
    """
    Holds the plan under validation, in the fixture plans directory.
    """

    @property
    def repository(self) -> Repository:
        """
        The repository this member names.
        """
        return Repository.parse(text=self)


def item_in_other_repository(
    item_identifier: str,
    plan_id: str = FixturePlanId.OTHER,
    notes_repository: NotesRepository = NotesRepository.OTHER,
) -> ItemReference:
    """
    :param item_identifier: An item of a plan in another repository's notes.
    :param plan_id: The plan holding it.
    :param notes_repository: The repository whose notes hold the plan.
    :return: The reference naming it.
    """
    return ItemReference(
        item_identifier=item_identifier,
        plan_id=plan_id,
        notes_repository=notes_repository.repository,
    )


def plan_in_other_repository(
    plan_id: str = FixturePlanId.EXPERIMENT,
    notes_repository: NotesRepository = NotesRepository.OTHER,
) -> PlanReference:
    """
    :param plan_id: A plan in another repository's notes.
    :param notes_repository: The repository whose notes hold the plan.
    :return: The reference naming every item of it.
    """
    return PlanReference(plan_id=plan_id, notes_repository=notes_repository.repository)


# %% publishing and reading the notes


def publish_fixture_plans(
    remote_root: Path, manifests: dict[str, dict[str, Any]] | None = None
) -> None:
    """
    Publish the fixture plans on :attr:`NotesRepository.OTHER`'s notes branch.

    :param remote_root: The directory standing in for GitHub.
    :param manifests: Manifests to publish in place of a fixture plan's, by plan id.
    """
    published = {
        plan_id: fixture_manifest(plan_id)
        for plan_id in (FixturePlanId.OTHER, FixturePlanId.EXPERIMENT)
    } | (manifests or {})
    publish_notes(
        remote_root,
        NotesRepository.OTHER.repository,
        {
            Path(plan_id) / PlanDocument.MANIFEST: yaml.safe_dump(manifest)
            for plan_id, manifest in published.items()
        },
    )


def manifest_depending_on(
    plan_id: str, item_identifier: str, reference: ItemReference
) -> dict[str, Any]:
    """
    :param plan_id: A fixture plan.
    :param item_identifier: An item of it.
    :param reference: What that item is to depend on, in place of what it does.
    :return: The fixture manifest, changed so.
    """
    manifest = fixture_manifest(plan_id)
    for item in manifest[ManifestKey.ITEMS.key]:
        if item[ManifestKey.IDENTIFIER.key] == item_identifier:
            item[ManifestKey.DEPENDS_ON.key] = [reference.text]
    return manifest


def plans_reading_other_repositories(remote_root: Path, scratch: Path) -> PlanDirectory:
    """
    :param remote_root: The directory standing in for GitHub.
    :param scratch: An empty directory to fetch other repositories' notes into.
    :return: The fixture plans, as :attr:`NotesRepository.THIS`'s notes, reading other
        repositories' plans from *remote_root*.
    """
    return PlanDirectory(
        directory=DatasetLocation.PLANS,
        repository=NotesRepository.THIS.repository,
        other_repositories=NotesBranchPlansReader(
            scratch=scratch,
            notes_branch_name=PersonalNotesSetting.BRANCH.default,
            remote_root=str(remote_root),
        ),
    )
