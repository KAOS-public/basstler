"""
The fixture plan as a session read it, and the edits a session or another writer makes
to it, for the tests of saving a plan two writers changed.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from basstler.plan.item_bootstrap.manifest_text import ManifestText
from basstler.plan.merge import PlanVersion
from basstler.plan.model import ItemStatus, ManifestKey, PlanManifest

from basstler_testing.constants.paths import DatasetLocation

# %% the plan as read, and the edits made to it


PLAN_IDENTIFIER = PlanManifest.from_file(path=DatasetLocation.BOOTSTRAP_PLAN).identifier
"""
The id the fixture plan carries.
"""

PLAN_REPOSITORY = PlanManifest.from_file(
    path=DatasetLocation.BOOTSTRAP_PLAN
).default_repository
"""
The repository the fixture plan's work is for, from whose checkout it is saved.
"""

FIRST_ITEM = "an-existing-item"
"""
The fixture item the session edits.
"""

SECOND_ITEM = "a-second-item"
"""
The fixture item the other writer edits.
"""


def read_version() -> PlanVersion:
    """
    :return: The fixture plan as the session read it.
    """
    return PlanVersion(
        manifest_text=DatasetLocation.BOOTSTRAP_PLAN.read_text(encoding="utf-8"),
        roadmap_text=DatasetLocation.BOOTSTRAP_ROADMAP.read_text(encoding="utf-8"),
    )


def set_item_fields(
    version: PlanVersion, item_identifier: str, values_by_key: dict[ManifestKey, Any]
) -> PlanVersion:
    """
    :param version: The plan to edit.
    :param item_identifier: The item to set fields on.
    :param values_by_key: The fields to set.
    :return: *version* with the item's fields set, its roadmap untouched.
    """
    return PlanVersion(
        manifest_text=ManifestText.from_text(
            manifest_text=version.manifest_text
        ).set_item_fields(
            plan_identifier=PLAN_IDENTIFIER,
            item_identifier=item_identifier,
            values_by_key=values_by_key,
        ),
        roadmap_text=version.roadmap_text,
    )


def blocked(version: PlanVersion, item_identifier: str) -> PlanVersion:
    """
    :return: *version* with the item marked blocked.
    """
    return set_item_fields(
        version, item_identifier, {ManifestKey.STATUS: ItemStatus.BLOCKED}
    )


def deferred(version: PlanVersion, item_identifier: str) -> PlanVersion:
    """
    :return: *version* with the item marked deferred.
    """
    return set_item_fields(
        version, item_identifier, {ManifestKey.STATUS: ItemStatus.DEFERRED}
    )


def finished(version: PlanVersion) -> PlanVersion:
    """
    :return: *version* with every item marked done.
    """
    for item_identifier in version.items_by_identifier:
        version = set_item_fields(
            version, item_identifier, {ManifestKey.STATUS: ItemStatus.DONE}
        )
    return version


def retitled(version: PlanVersion) -> PlanVersion:
    """
    :return: *version* with another title.
    """
    return PlanVersion(
        manifest_text=ManifestText.from_text(
            manifest_text=version.manifest_text
        ).set_top_level_field(
            manifest_key=ManifestKey.TITLE,
            value="A plan with a new title",
            following=ManifestKey.IDENTIFIER,
        ),
        roadmap_text=version.roadmap_text,
    )


def add_new_item(version: PlanVersion) -> PlanVersion:
    """
    :return: *version* with :attr:`DatasetLocation.MERGE_NEW_ITEM` appended.
    """
    return PlanVersion(
        manifest_text=ManifestText.from_text(
            manifest_text=version.manifest_text
        ).add_item(block=DatasetLocation.MERGE_NEW_ITEM.read_text(encoding="utf-8")),
        roadmap_text=version.roadmap_text,
    )


def without_item(version: PlanVersion, item_identifier: str) -> PlanVersion:
    """
    :return: *version* with the item's block removed, as a save drops a landed item.
    """
    manifest = ManifestText.from_text(manifest_text=version.manifest_text)
    start, end = manifest.locate_item_block(
        plan_identifier=PLAN_IDENTIFIER, item_identifier=item_identifier
    )
    return PlanVersion(
        manifest_text="\n".join(manifest.lines[:start] + manifest.lines[end:]),
        roadmap_text=version.roadmap_text,
    )


def version_with_items(items: list[dict[str, Any]]) -> PlanVersion:
    """
    :param items: The items to hold, as loaded.
    :return: The fixture plan, holding those items instead of its own.
    """
    version = read_version()
    manifest = PlanManifest(
        content={**version.manifest_content, ManifestKey.ITEMS.key: items}
    )
    return PlanVersion(manifest_text=manifest.text, roadmap_text=version.roadmap_text)


def without_a_name(item: dict[str, Any]) -> dict[str, Any]:
    """
    :param item: An item, as loaded.
    :return: *item* with neither an id nor a branch.
    """
    names = (ManifestKey.IDENTIFIER.key, ManifestKey.BRANCH.key)
    return {key: value for key, value in item.items() if key not in names}


def set_roadmap(version: PlanVersion, roadmap: Path) -> PlanVersion:
    """
    :return: *version* with its roadmap replaced by *roadmap*'s text.
    """
    return PlanVersion(
        manifest_text=version.manifest_text,
        roadmap_text=roadmap.read_text(encoding="utf-8"),
    )
