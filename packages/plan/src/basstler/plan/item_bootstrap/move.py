"""
Moving an item from one plan into another.
"""

from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import dataclass, replace
from pathlib import Path

import yaml

from basstler.git.commands import GitCommandRunner
from basstler.git.personal_notes import PersonalNotesBranch
from basstler.github.pull_request_source import PullRequestSource
from basstler.github.repository import Repository
from basstler.locations import ProjectLocation
from basstler.personal_notes.branch import (
    NotesBranchWriter,
    NotesEdit,
    NotesWriteOutcome,
)
from basstler.plan.dependencies import DependencyReference, ItemReference
from basstler.plan.exceptions import DuplicateItemId, PlanValidationError
from basstler.plan.item_bootstrap.exceptions import (
    ItemSharesValueError,
    MovedItemLandedError,
    PlanHandedOverError,
    PlanLeftWithoutItemsError,
    UnknownItemError,
    UnknownPlanError,
)
from basstler.plan.item_bootstrap.manifest_text import ManifestText
from basstler.plan.item_bootstrap.report import BootstrapReport
from basstler.plan.merge import PlanVersion
from basstler.plan.model import HandoverRecord, ManifestKey, PlanDocument
from basstler.plan.save_staging import PlanSave
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its command prints through.
"""

PUSH_ATTEMPTS = 5
"""
How many pushes to make before giving up on a notes branch that keeps moving.
"""

PLAN_SITE_BUILD_START_MODULE = "basstler.plan_site.build_start"
"""
The command starting the plan site's build, in a distribution this one does not require.
"""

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

    def push(self, *, project_root: Path) -> BootstrapReport:
        """
        Make the move on the latest notes branch, push it and start the plan site's
        build.

        :param project_root: The clone whose settings say where the notes are.
        :raises CommandFailure: If the move is refused; nothing is pushed.
        :raises NotesPushRejectedError: If every push was rejected.
        :return: The item in the plan it joined.
        """
        outcome = NotesBranchWriter(
            branch=PersonalNotesBranch.from_clone(
                git=GitCommandRunner.build_with_network_timeout(
                    working_directory=project_root
                ),
                environment=os.environ,
            ),
            push_attempts=PUSH_ATTEMPTS,
        ).write(
            edit=self,
            message=f"Move plan item {self.item_identifier} from {self.plan_identifier} "
            f"to {self.destination_plan_identifier}",
        )
        if outcome is NotesWriteOutcome.UNCHANGED:
            logger.warning(
                f"{self.item_identifier!r} was in plan "
                f"{self.destination_plan_identifier!r} already, put there by an earlier "
                "push or by somebody else."
            )
        self.start_site_build(project_root=project_root)
        logger.warning(
            f"Say on the tracking issues of plans {self.plan_identifier!r} and "
            f"{self.destination_plan_identifier!r} that {self.item_identifier!r} moved, "
            "and copy the roadmap rules it needs."
        )
        return BootstrapReport(
            plan_identifier=self.destination_plan_identifier,
            item_identifier=self.item_identifier,
        )

    @staticmethod
    def start_site_build(*, project_root: Path) -> None:
        """
        Start the plan site's build and print what came of it; the move stands either
        way.

        :param project_root: The clone whose notes the site shows.
        """
        started = subprocess.run(
            [sys.executable, "-m", PLAN_SITE_BUILD_START_MODULE],
            cwd=project_root,
            capture_output=True,
            encoding="utf-8",
        )
        logger.warning(f"{started.stdout}{started.stderr}".strip())

    def apply(self, *, root: Path) -> None:
        """
        :meth:`NotesEdit.apply`, holding every changed plan to the rules of a save but
        for two: the item, accepted when it was recorded, is not held to those of a new
        one, and only the plan it joins to the size limits. A move made already changes
        nothing.

        :raises CommandFailure: If the item cannot be moved, or a changed plan breaks a
            rule.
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
        self.confirm_plans_are_kept_here(versions=versions)
        if self.is_made_in(versions=versions):
            return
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
                holds_to_limits=plan_identifier == self.destination_plan_identifier,
            ).stage()
            self.confirm_nothing_was_dropped(plans_directory=plans_directory)
        self.warn_of_side_effects(versions=versions, changed_versions=changed_versions)

    def warn_of_side_effects(
        self,
        *,
        versions: dict[str, PlanVersion],
        changed_versions: dict[str, PlanVersion],
    ) -> None:
        """
        Name what the move changes beside the item's plan and track.

        :param versions: Every plan before the move, by id.
        :param changed_versions: The plans the move changed, after it.
        """
        left = versions[self.plan_identifier]
        focus, new_focus = (
            ", ".join(version.manifest_content.get(ManifestKey.FOCUS.key) or ["none"])
            for version in (left, versions[self.destination_plan_identifier])
        )
        item = left.items_by_identifier[self.item_identifier]
        if not item.get(ManifestKey.FOCUS.key) and focus != new_focus:
            logger.warning(
                f"{self.item_identifier!r} names no focus of its own: it served its "
                f"plan's ({focus}) and now serves the joined plan's ({new_focus})."
            )
        for plan_identifier, version in changed_versions.items():
            record = version.manifest_content.get(ManifestKey.HANDED_OVER.key)
            if record is not None:
                logger.warning(
                    f"Plan {plan_identifier!r} was handed over: tell "
                    f"{HandoverRecord.from_json(data=record).receiver_login} that "
                    f"{self.item_identifier!r} moved, since their copy names it where "
                    "it was."
                )

    def confirm_plans_are_kept_here(self, *, versions: dict[str, PlanVersion]) -> None:
        """
        :param versions: Every plan of the notes branch, by id.
        :raises UnknownPlanError: If there is no such plan to leave or to join.
        :raises PlanHandedOverError: If either plan was handed over.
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

    def is_made_in(self, *, versions: dict[str, PlanVersion]) -> bool:
        """
        :param versions: Every plan of the notes branch, by id.
        :return: Whether the item is where this move puts it, and only there, as after a
            push whose answer was lost.
        """
        left = versions[self.plan_identifier].items_by_identifier
        joined = versions[self.destination_plan_identifier].items_by_identifier
        return (
            self.item_identifier not in left
            and self.item_identifier in joined
            and joined[self.item_identifier].get(ManifestKey.TRACK.key) == self.track
        )

    def confirm_can_move(self, *, versions: dict[str, PlanVersion]) -> None:
        """
        :param versions: Every plan of the notes branch, by id.
        :raises UnknownItemError: If the plan to leave has no such item.
        :raises PlanValidationError: If the plan to join has an item of that id.
        :raises ItemInBracketsError: If the item is not written over lines of its own.
        :raises ItemSharesValueError: If the item has a YAML anchor or alias.
        """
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
                problems=[
                    DuplicateItemId(
                        duplicate_identifiers=[self.item_identifier],
                        plan_identifier=self.destination_plan_identifier,
                    )
                ]
            )
        shared_name = ManifestText.from_text(
            manifest_text=versions[self.plan_identifier].manifest_text
        ).shared_name_in_item(item_identifier=self.item_identifier)
        if shared_name is not None:
            raise ItemSharesValueError(
                item_identifier=self.item_identifier, shared_name=shared_name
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
        left, joined = (
            ManifestText.from_text(manifest_text=versions[plan].manifest_text)
            for plan in (self.plan_identifier, self.destination_plan_identifier)
        )
        manifest_texts = {
            **{plan: version.manifest_text for plan, version in versions.items()},
            self.plan_identifier: left.without_commented_item(
                item_identifier=self.item_identifier
            ),
            self.destination_plan_identifier: joined.add_item(
                block=left.commented_item(
                    item_identifier=self.item_identifier,
                    indentation=joined.item_indentation(),
                )
            ),
        }
        moved_versions = {
            plan: replace(
                version,
                manifest_text=self.with_references_renamed(
                    plan_identifier=plan, manifest_text=manifest_texts[plan]
                ),
            )
            for plan, version in versions.items()
        }
        return {
            plan: version
            for plan, version in moved_versions.items()
            if version != versions[plan]
        }

    def with_references_renamed(
        self, *, plan_identifier: str, manifest_text: str
    ) -> str:
        """
        :param plan_identifier: The id of a plan.
        :param manifest_text: Its manifest, already without the moved item or with it.
        :return: The manifest with every ``depends_on`` entry naming what it named before
            the move, and the moved item on its new track.
        """
        manifest = ManifestText.from_text(manifest_text=manifest_text)
        items = manifest.items_node
        if manifest.lists_no_items(items=items):
            return manifest_text
        text_by_value: dict[yaml.Node, str] = {}
        for item in items.value:
            is_moved = (
                plan_identifier == self.destination_plan_identifier
                and manifest.identifier_of(item=item) == self.item_identifier
            )
            track = manifest.value_node(mapping=item, manifest_key=ManifestKey.TRACK)
            if is_moved and track is not None:
                text_by_value[track] = ManifestKey.TRACK.render_scalar(
                    value=self.track
                ).removeprefix(f"{ManifestKey.TRACK.key}: ")
            dependencies = manifest.value_node(
                mapping=item, manifest_key=ManifestKey.DEPENDS_ON
            )
            if not isinstance(dependencies, yaml.SequenceNode):
                continue
            for entry in dependencies.value:
                written = DependencyReference.from_text(text=entry.value).qualified_in(
                    plan_id=self.plan_identifier if is_moved else plan_identifier
                )
                moved = self.reference_after_move(reference=written)
                new_text = moved.written_in(plan_id=plan_identifier).text
                if (is_moved or moved != written) and new_text != entry.value:
                    text_by_value[entry] = f'"{new_text}"'
        return manifest.with_values(text_by_value=text_by_value)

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
