"""
Moving an item from one plan into another.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, replace
from pathlib import Path

from basstler.git.commands import GitCommandRunner
from basstler.git.personal_notes import PersonalNotesBranch
from basstler.github.pull_request_source import PullRequestSource
from basstler.github.repository import Repository
from basstler.locations import ProjectLocation
from basstler.personal_notes.branch import NotesBranchWriter, NotesEdit
from basstler.plan.dependencies import DependencyReference, ItemReference
from basstler.plan.exceptions import DuplicateItemId, PlanValidationError
from basstler.plan.item_bootstrap.exceptions import (
    MovedItemLandedError,
    PlanHandedOverError,
    PlanLeftWithoutItemsError,
    UnknownItemError,
    UnknownPlanError,
)
from basstler.plan.item_bootstrap.manifest_text import ManifestText
from basstler.plan.item_bootstrap.report import BootstrapReport
from basstler.plan.merge import ItemPart, PlanVersion
from basstler.plan.model import HandoverRecord, ManifestKey, PlanDocument, PlanManifest
from basstler.plan.save_staging import PlanSave

# %% moving an item


@dataclass(frozen=True, kw_only=True)
class ItemMove(NotesEdit):
    """
    Moves one item into another plan as it is, with every reference to it, in one commit
    of the notes branch.
    """

    plan_identifier: str
    """
    The plan the item leaves.
    """

    item_identifier: str
    """
    The item, whose id stays the same.
    """

    destination_plan_identifier: str
    """
    The plan the item joins.
    """

    track: str
    """
    The track of the joined plan the item is on.
    """

    origin_url: str
    """
    The URL of the moving checkout's ``origin``; a changed plan for another repository
    is refused.
    """

    notes_repository: Repository | None
    """
    The repository whose notes hold the plans, which an entry may name; ``None`` when
    the notes remote names no repository.
    """

    pull_request_source: PullRequestSource
    """
    Where the changed plans' pull requests are read from, as in every save of a plan.
    """

    def push(self, *, project_root: Path, push_attempts: int = 5) -> BootstrapReport:
        """
        Make the move on the latest notes branch and push it.

        :param project_root: The clone whose settings say where the notes are.
        :param push_attempts: How many pushes to make before giving up on a branch that
            keeps moving.
        :raises CommandFailure: If the move is refused; nothing is pushed.
        :raises NotesPushRejectedError: If every push was rejected.
        :return: The item in the plan it joined.
        """
        NotesBranchWriter(
            branch=PersonalNotesBranch.from_clone(
                git=GitCommandRunner.build_with_network_timeout(
                    working_directory=project_root
                ),
                environment=os.environ,
            ),
            push_attempts=push_attempts,
        ).write(
            edit=self,
            message=f"Move plan item {self.item_identifier} from {self.plan_identifier} "
            f"to {self.destination_plan_identifier}",
        )
        return BootstrapReport(
            plan_identifier=self.destination_plan_identifier,
            item_identifier=self.item_identifier,
        )

    def apply(self, *, root: Path) -> None:
        """
        :meth:`NotesEdit.apply`, holding every changed plan to the rules of a save.

        :raises CommandFailure: If the item cannot be moved, or a changed plan breaks a
            rule or a size limit.
        """
        plans_directory = root / ProjectLocation.PLANS
        versions = {
            manifest_path.parent.name: PlanVersion.from_directory(
                directory=manifest_path.parent
            )
            for manifest_path in sorted(
                plans_directory.glob(f"*/{PlanDocument.MANIFEST}")
            )
        }
        self.confirm_can_move(versions=versions)
        changed_versions = self.changed_versions(versions=versions)
        for plan_identifier, version in changed_versions.items():
            version.write(directory=plans_directory / plan_identifier)
        # The plan the item joined comes first: it says whether the item is finished.
        for plan_identifier in dict.fromkeys(
            [
                self.destination_plan_identifier,
                self.plan_identifier,
                *changed_versions,
            ]
        ):
            PlanSave(
                plan_identifier=plan_identifier,
                read=plans_directory / plan_identifier,
                session=plans_directory / plan_identifier,
                notes_checkout=root,
                origin_url=self.origin_url,
                pull_request_source=self.pull_request_source,
            ).stage()
            self.confirm_nothing_was_dropped(plans_directory=plans_directory)

    def confirm_can_move(self, *, versions: dict[str, PlanVersion]) -> None:
        """
        :param versions: Every plan of the notes branch, by id.
        :raises UnknownPlanError: If there is no such plan to leave or to join.
        :raises PlanHandedOverError: If either plan was handed over.
        :raises UnknownItemError: If the plan to leave has no such item.
        :raises PlanValidationError: If the plan to join has an item of that id.
        """
        for plan_identifier in (self.plan_identifier, self.destination_plan_identifier):
            if plan_identifier not in versions:
                raise UnknownPlanError(
                    plan_identifier=plan_identifier,
                    manifest_path=PlanDocument.MANIFEST.path_within_notes_branch(
                        plan_identifier=plan_identifier
                    ),
                )
            handed_over = versions[plan_identifier].manifest_content.get(
                ManifestKey.HANDED_OVER.key
            )
            if handed_over is not None:
                raise PlanHandedOverError(
                    plan_identifier=plan_identifier,
                    record=HandoverRecord.from_json(data=handed_over),
                )
        if (
            self.item_identifier
            not in versions[self.plan_identifier].items_by_identifier
        ):
            raise UnknownItemError(
                plan_identifier=self.plan_identifier,
                item_identifier=self.item_identifier,
            )
        if (
            self.item_identifier
            in versions[self.destination_plan_identifier].items_by_identifier
        ):
            raise PlanValidationError(
                problems=[DuplicateItemId(duplicate_identifiers=[self.item_identifier])]
            )

    def confirm_nothing_was_dropped(self, *, plans_directory: Path) -> None:
        """
        :param plans_directory: Every plan as the move leaves it.
        :raises MovedItemLandedError: If the save dropped the item as finished.
        :raises PlanLeftWithoutItemsError: If the save removed the plan the item left.
        """
        joined = PlanVersion.from_directory(
            directory=plans_directory / self.destination_plan_identifier
        )
        if self.item_identifier not in joined.items_by_identifier:
            raise MovedItemLandedError(
                plan_identifier=self.plan_identifier,
                item_identifier=self.item_identifier,
            )
        if not (plans_directory / self.plan_identifier).exists():
            raise PlanLeftWithoutItemsError(
                plan_identifier=self.plan_identifier,
                item_identifier=self.item_identifier,
            )

    def changed_versions(
        self, *, versions: dict[str, PlanVersion]
    ) -> dict[str, PlanVersion]:
        """
        :param versions: Every plan of the notes branch, by id.
        :return: Each plan the move changes, as it stands after the move.
        """
        left = versions[self.plan_identifier]
        joined = versions[self.destination_plan_identifier]
        moved_part = ItemPart(item_identifier=self.item_identifier)
        moved_versions = {
            **versions,
            self.plan_identifier: moved_part.copied_from(session=joined, onto=left),
            self.destination_plan_identifier: moved_part.copied_from(
                session=left, onto=joined
            ),
        }
        renamed_versions = {
            plan_identifier: self.with_references_renamed(
                plan_identifier=plan_identifier, version=version
            )
            for plan_identifier, version in moved_versions.items()
        }
        return {
            plan_identifier: version
            for plan_identifier, version in renamed_versions.items()
            if version != versions[plan_identifier]
        }

    def with_references_renamed(
        self, *, plan_identifier: str, version: PlanVersion
    ) -> PlanVersion:
        """
        :param plan_identifier: The id of a plan.
        :param version: The plan, already without the moved item or with it.
        :return: The plan with every ``depends_on`` entry naming what it named before
            the move, and the moved item on its new track.
        """
        manifest_text = version.manifest_text
        for item in PlanManifest(content=version.manifest_content).items:
            is_moved = (
                plan_identifier == self.destination_plan_identifier
                and item.identifier == self.item_identifier
            )
            dependencies = [
                self.reference_after_move(
                    reference=DependencyReference.from_text(text=entry).qualified_in(
                        plan_id=self.plan_identifier if is_moved else plan_identifier
                    )
                )
                .written_in(plan_id=plan_identifier)
                .text
                for entry in item.dependencies
            ]
            values_by_key: dict[ManifestKey, str | list[str]] = {}
            if is_moved:
                values_by_key[ManifestKey.TRACK] = self.track
            if dependencies != item.dependencies:
                values_by_key[ManifestKey.DEPENDS_ON] = dependencies
            if not values_by_key:
                continue
            manifest_text = ManifestText.from_text(
                manifest_text=manifest_text
            ).set_item_fields(
                plan_identifier=plan_identifier,
                item_identifier=item.identifier,
                values_by_key=values_by_key,
            )
        return PlanVersion(
            manifest_text=manifest_text, roadmap_text=version.roadmap_text
        )

    def reference_after_move(
        self, *, reference: DependencyReference
    ) -> DependencyReference:
        """
        :param reference: What an item depended on before the move, naming its plan.
        :return: The same work after the move.
        """
        moved = ItemReference(
            item_identifier=self.item_identifier, plan_id=self.plan_identifier
        )
        if reference.relative_to(notes_repository=self.notes_repository) != moved:
            return reference
        return replace(moved, plan_id=self.destination_plan_identifier)
