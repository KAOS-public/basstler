"""
Recording an item in its plan.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from basstler.plan.dependencies import DependencyReference
from basstler.plan.difficulty import HasDifficulty
from basstler.plan.item_bootstrap.documents import PlanDocuments
from basstler.plan.item_bootstrap.exceptions import IncompleteNewItemError
from basstler.plan.item_bootstrap.manifest_text import ManifestText
from basstler.plan.item_bootstrap.report import BootstrapReport, LandedRemoval
from basstler.plan.item_bootstrap.sources_to_add import HasSourcesToAdd
from basstler.plan.model import (
    ItemIndentation,
    ItemStatus,
    ManifestKey,
    PlanItem,
)
from basstler.plan.work_classification import WorkKind

# %% recording an item


@dataclass(frozen=True, kw_only=True)
class ItemRecordRequest(HasSourcesToAdd, HasDifficulty):
    """
    What recording one item needs: where it goes, what it is, and what to say about it.
    """

    plan_identifier: str
    """
    The plan the item belongs to.
    """

    item_identifier: str
    """
    The item's id, created if the plan does not track it yet.
    """

    status: ItemStatus
    """
    The status to set on the item.
    """

    title: str | None = None
    """
    The item's title, required when the entry does not exist yet; ``None`` leaves an
    existing item's as it is.
    """

    track: str | None = None
    """
    The track the item belongs to, required when the entry does not exist yet; ``None``
    leaves an existing item's as it is.
    """

    depends_on: list[DependencyReference] | None = None
    """
    What the item depends on, replacing what it depended on before; ``None`` leaves an
    existing item's as it is.
    """

    kind: WorkKind | None = None
    """
    What the item does to the code; ``None`` leaves an existing item's as it is.
    """

    roadmap_entry: str | None = None
    """
    A standing rule of the plan the item settled, added to its roadmap; ``None`` leaves
    the roadmap as it is.
    """

    @property
    def difficulty_value(self) -> dict[ManifestKey, str]:
        """
        :return: The manifest value to write for :attr:`difficulty`, empty when it is
            not set.
        """
        if self.difficulty is None:
            return {}
        return {ManifestKey.DIFFICULTY: self.difficulty.value}

    @property
    def kind_value(self) -> dict[ManifestKey, str]:
        """
        :return: The manifest value to write for :attr:`kind`, empty when it is not set.
        """
        if self.kind is None:
            return {}
        return {ManifestKey.KIND: self.kind.value}

    @property
    def placement_values(self) -> dict[ManifestKey, str]:
        """
        :return: The manifest values to write for :attr:`title` and :attr:`track`,
            without the one that is not set.
        """
        values = {ManifestKey.TITLE: self.title, ManifestKey.TRACK: self.track}
        return {key: value for key, value in values.items() if value is not None}

    @property
    def depends_on_value(self) -> dict[ManifestKey, tuple[str, ...]]:
        """
        :return: The manifest value to write for :attr:`depends_on`, each entry once,
            empty when it is not set.
        """
        if self.depends_on is None:
            return {}
        entries = dict.fromkeys(reference.text for reference in self.depends_on)
        return {ManifestKey.DEPENDS_ON: tuple(entries)}

    def render_new_item(self, *, indentation: ItemIndentation) -> str:
        """
        Render a brand-new item block, in the field order ``plan-schema.md`` documents.

        :param indentation: How the manifest it is added to indents its items.
        :raises IncompleteNewItemError: If a field a new entry cannot omit is missing.
        :return: The block's text, newline-terminated.
        """
        required = {
            ManifestKey.TITLE: self.title,
            ManifestKey.TRACK: self.track,
            ManifestKey.DIFFICULTY: self.difficulty,
        }
        missing = tuple(
            manifest_key for manifest_key, value in required.items() if not value
        )
        if missing:
            raise IncompleteNewItemError(
                item_identifier=self.item_identifier, missing_keys=missing
            )
        body = {
            ManifestKey.TITLE: self.title,
            ManifestKey.BRANCH: None,
            ManifestKey.TRACK: self.track,
            ManifestKey.DEPENDS_ON: (),
            **self.depends_on_value,
            ManifestKey.STATUS: self.status.value,
            **self.difficulty_value,
            **self.kind_value,
            **PlanItem(content={}).values_adding_sources(added=self.sources_to_add),
        }
        return ManifestKey.IDENTIFIER.render(
            value=self.item_identifier, opening_the_item=True, indentation=indentation
        ) + "".join(
            manifest_key.render(value=value, indentation=indentation)
            for manifest_key, value in body.items()
        )

    def roadmap_after(self, *, roadmap_text: str) -> str:
        """
        :param roadmap_text: The roadmap as it stands.
        :return: The roadmap with :attr:`roadmap_entry` appended as one standing rule,
            or unchanged when there is none.
        """
        if self.roadmap_entry is None:
            return roadmap_text
        return f"{roadmap_text.rstrip(chr(10))}\n- {' '.join(self.roadmap_entry.split())}\n"

    def record(self, *, project_root: Path) -> BootstrapReport:
        """
        Write or update the item's manifest entry, and add its roadmap entry when it has
        one, then push both.

        :param project_root: The repository to run within.
        :raises UnknownPlanError: If the plan has no manifest on the notes branch.
        :raises IncompleteNewItemError: If a new entry is missing a field it cannot
            omit.
        :return: What was recorded.
        """
        documents = PlanDocuments.load(
            plan_identifier=self.plan_identifier, project_root=project_root
        )
        manifest = ManifestText.from_text(manifest_text=documents.manifest_text)
        created_item = not documents.has_item(item_identifier=self.item_identifier)
        if created_item:
            manifest_text = manifest.add_item(
                block=self.render_new_item(indentation=manifest.item_indentation())
            )
        else:
            manifest_text = manifest.set_item_fields(
                plan_identifier=self.plan_identifier,
                item_identifier=self.item_identifier,
                values_by_key={
                    **self.placement_values,
                    **self.depends_on_value,
                    ManifestKey.STATUS: self.status.value,
                    **self.difficulty_value,
                    **self.kind_value,
                    **PlanItem(
                        content=documents.item(item_identifier=self.item_identifier)
                    ).values_adding_sources(added=self.sources_to_add),
                },
            )
        saved = documents.save(
            manifest_text=manifest_text,
            roadmap_text=self.roadmap_after(roadmap_text=documents.roadmap_text),
            project_root=project_root,
        )
        saved_item = saved.items_by_identifier.get(self.item_identifier)
        return BootstrapReport(
            plan_identifier=self.plan_identifier,
            item_identifier=self.item_identifier,
            created_item=created_item,
            removal=LandedRemoval.from_saved_plan(
                saved=saved, item_identifier=self.item_identifier
            ),
            depends_on=(
                tuple(PlanItem(content=saved_item).dependencies)
                if self.depends_on is not None and saved_item is not None
                else None
            ),
        )
