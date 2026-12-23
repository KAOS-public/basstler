"""
Builders for raw, plan.yaml-shaped mappings, for tests that need a manifest with only
the fields they care about.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pydantic

from basstler.plan.citation_type import CitationType
from basstler.plan.exceptions import InvalidSchemaVersion
from basstler.plan.model import (
    ClaimHolder,
    ItemClaim,
    ItemStatus,
    ManifestKey,
    ReferenceSource,
    TakenClaim,
)
from basstler.plan.difficulty import ItemDifficulty
from basstler.plan.work_classification import WorkKind

from basstler_testing.fixture_plans import PLAN_UNDER_TEST_ID

# %% manifests

ITEM_SOURCE = ReferenceSource(
    citation_key="reference-implementation",
    citation_type=CitationType.SOFTWARE,
    title="A reference implementation",
    web_url=pydantic.HttpUrl("https://example.org/reference-implementation"),
    relevance="How it orders the work, to compare with ours",
)
"""
A page an item names to read while implementing it.
"""

CLAIM_HOLDER = ClaimHolder(login="claim-holder", session_or_machine="session_01")
"""
The orchestrator holding :data:`ITEM_CLAIM`.
"""

ITEM_CLAIM = ItemClaim(
    holder=CLAIM_HOLDER,
    claimed_at=datetime(2026, 12, 1, 9, tzinfo=UTC),
    renewed_at=datetime(2026, 12, 1, 12, tzinfo=UTC),
)
"""
A claim on an item, made and renewed on the same day.
"""

TAKEN_OVER_CLAIM = ItemClaim(
    holder=ClaimHolder(
        login="second-holder", session_or_machine="https://claude.ai/code/session_02"
    ),
    claimed_at=datetime(2026, 12, 3, 9, tzinfo=UTC),
    renewed_at=datetime(2026, 12, 3, 9, tzinfo=UTC),
    taken_from=TakenClaim(
        holder=ITEM_CLAIM.holder,
        claimed_at=ITEM_CLAIM.claimed_at,
        renewed_at=ITEM_CLAIM.renewed_at,
    ),
)
"""
A claim another holder took over from :data:`ITEM_CLAIM`.
"""

ANOTHER_SOURCE = ReferenceSource(
    citation_key="design-notes",
    citation_type=CitationType.WEBPAGE,
    title="The design notes",
    web_url=pydantic.HttpUrl("https://example.org/design-notes"),
)
"""
A second page, at another address than :data:`ITEM_SOURCE` and with no note.
"""


def minimal_plan(**overrides: Any) -> dict[str, Any]:
    """
    Build one raw, plan.yaml-shaped ``dict`` with a single not-started item - the
    smallest input :meth:`PlanValidator.validate`/:meth:`Plan.from_mapping` accept, for tests
    that only care about one specific field.

    :param overrides: Top-level keys to replace in the returned mapping.
    """
    plan = {
        ManifestKey.SCHEMA_VERSION.key: InvalidSchemaVersion.supported_version,
        ManifestKey.IDENTIFIER.key: PLAN_UNDER_TEST_ID,
        ManifestKey.TITLE.key: "Test Plan",
        ManifestKey.DESCRIPTION.key: "A plan.",
        ManifestKey.DEFAULT_REPOSITORY.key: "owner/repo",
        ManifestKey.WAVES.key: [
            {ManifestKey.IDENTIFIER.key: "wave-1", ManifestKey.NAME.key: "Wave 1"}
        ],
        ManifestKey.TRACKS.key: [
            {
                ManifestKey.IDENTIFIER.key: "track-1",
                ManifestKey.NAME.key: "Track 1",
                ManifestKey.WAVE.key: "wave-1",
            }
        ],
        ManifestKey.ITEMS.key: [manifest_item("a", title="Item A")],
    }
    plan.update(overrides)
    return plan


def manifest_item(identifier: str, **overrides: Any) -> dict[str, Any]:
    """
    Build one raw, plan.yaml-shaped item ``dict``, keyed by :class:`ManifestKey` so a
    manifest key is spelled in one place.

    :param identifier: The item's ``id``, also used as its ``branch`` and
        ``title`` unless overridden.
    :param overrides: Further keys, named after their :class:`ManifestKey`
        member - a ``None`` value leaves that key out of the manifest
        entirely.
    """
    entry = {
        ManifestKey.IDENTIFIER.key: identifier,
        ManifestKey.TITLE.key: identifier.upper(),
        ManifestKey.BRANCH.key: identifier,
        ManifestKey.TRACK.key: "track-1",
        ManifestKey.STATUS.key: ItemStatus.NOT_STARTED.value,
        ManifestKey.DIFFICULTY.key: ItemDifficulty.ROUTINE.value,
        ManifestKey.KIND.key: WorkKind.FEATURE.value,
    }
    entry.update(
        {
            next(
                manifest_key for manifest_key in ManifestKey if manifest_key.key == key
            ).key: value
            for key, value in overrides.items()
        }
    )
    return {key: value for key, value in entry.items() if value is not None}
