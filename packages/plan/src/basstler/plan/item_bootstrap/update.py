"""
Setting an item's recorded fields.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from basstler.plan.item_bootstrap.documents import PlanDocuments
from basstler.plan.item_bootstrap.manifest_text import ManifestText
from basstler.plan.item_bootstrap.report import BootstrapReport
from basstler.plan.item_bootstrap.sources_to_add import HasSourcesToAdd
from basstler.plan.item_bootstrap.vocabulary import BlockScalarStyle
from basstler.plan.model import (
    ManifestKey,
    PlanItem,
    Prose,
)

# %% updating an item


@dataclass(frozen=True, kw_only=True)
class RecordedNote:
    """
    The note an item's manifest entry carries, as YAML read it back.
    """

    text: str | None
    """
    The note's text, or ``None`` where the item carries none.
    """

    style: BlockScalarStyle
    """
    How the note is written in the manifest, which decides how its paragraphs read back.
    """

    def extended_by(self, *, addition: str) -> str:
        """
        The note with *addition* as a further paragraph, its paragraphs separated by
        blank lines as :class:`basstler.plan.model.Prose` reads them.

        :param addition: The text to add, as its author wrote it.
        :return: The whole note.
        """
        paragraphs = [
            paragraph
            for paragraph in self.style.paragraph_separator.split(
                (self.text or "").strip()
            )
            if paragraph
        ]
        paragraphs.append(addition.strip())
        return "\n\n".join(paragraphs)


@dataclass(frozen=True, kw_only=True)
class ItemUpdateRequest(HasSourcesToAdd):
    """
    What updating one item needs: which item, and which fields to set on it.
    """

    plan_identifier: str
    """
    The plan the item belongs to.
    """

    item_identifier: str
    """
    The item being updated, which must already be tracked.
    """

    values_by_key: dict[ManifestKey, Any]
    """
    The value to write to each key, in the order they are applied.
    """

    notes_to_append: str | None = None
    """
    A further paragraph for the item's recorded note, rather than a replacement for it.
    """

    def update(self, *, project_root: Path) -> BootstrapReport:
        """
        Set the item's fields and push the manifest, leaving the roadmap alone.

        A replaced note marks the item's judged fields stale, as
        :meth:`PlanItem.stale_judgements_after` decides.

        :param project_root: The repository to run within.
        :raises UnknownPlanError: If the plan has no manifest on the notes branch.
        :raises UnknownItemError: If the plan tracks no item of that id.
        :return: What was written.
        """
        documents = PlanDocuments.load(
            plan_identifier=self.plan_identifier, project_root=project_root
        )
        manifest = ManifestText.from_text(manifest_text=documents.manifest_text)
        item = PlanItem(content=documents.item(item_identifier=self.item_identifier))
        values_by_key = {
            **self.values_by_key,
            **item.values_adding_sources(added=self.sources_to_add),
            ManifestKey.STALE_JUDGEMENTS: item.stale_judgements_after(
                values_by_key=self.values_by_key
            ),
        }
        if self.notes_to_append is not None:
            recorded = RecordedNote(
                text=documents.item(item_identifier=self.item_identifier).get(
                    ManifestKey.NOTES.key
                ),
                style=manifest.block_scalar_style(
                    plan_identifier=self.plan_identifier,
                    item_identifier=self.item_identifier,
                    manifest_key=ManifestKey.NOTES,
                ),
            )
            values_by_key[ManifestKey.NOTES] = recorded.extended_by(
                addition=self.notes_to_append
            )
        manifest_text = manifest.set_item_fields(
            plan_identifier=self.plan_identifier,
            item_identifier=self.item_identifier,
            values_by_key=values_by_key,
        )
        saved = documents.save(
            manifest_text=manifest_text,
            roadmap_text=documents.roadmap_text,
            project_root=project_root,
        )
        written_note = values_by_key.get(ManifestKey.NOTES)
        saved_item = saved.items_by_identifier.get(self.item_identifier)
        return BootstrapReport(
            plan_identifier=self.plan_identifier,
            item_identifier=self.item_identifier,
            note_paragraphs=(
                len(Prose(text=written_note).paragraphs)
                if written_note is not None
                else None
            ),
            blocker_count=(
                len(PlanItem(content=saved_item).blockers)
                if ManifestKey.BLOCKERS in values_by_key and saved_item is not None
                else None
            ),
        )
