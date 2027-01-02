"""
Tests for :mod:`basstler.plan_site`: whatever YAML reads under one key of one plan, the
site is built and the other plans are on it.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from enum import Enum
from pathlib import Path
from typing import Any

import pytest
import yaml

from basstler.plan.model import ManifestKey, PlanDocument, PlanManifest
from basstler_testing.constants.site import SitePlan
from basstler_testing.recorded_pull_requests import RecordedPullRequestSource

from .test_recommendations import hub_site_over, publish_registry


class Written(Enum):
    """
    What stands under a key besides a value.
    """

    NOTHING = "the key is left out"
    """
    The mapping lacks the key.
    """


def a_value_of_each_kind() -> tuple[Any, ...]:
    """
    :return: At least one value of every kind YAML reads, and no key at all.
    """
    numbers = (0, 5, -1, 1.5, True, False)
    texts = (None, "", "a-word", date(2027, 1, 2), datetime(2027, 1, 2, tzinfo=UTC))
    collections = (b"bytes", [], [5], [{}], [[1]], {}, {"a": 1}, set(), {1})
    return (Written.NOTHING, *numbers, *texts, *collections)


def written_under(mapping: dict[str, Any], key: str, written: Any) -> dict[str, Any]:
    """
    :return: The mapping holding *written* under the key, or lacking the key.
    """
    if written is Written.NOTHING:
        return {name: value for name, value in mapping.items() if name != key}
    return {**mapping, key: written}


class KeysRead(Enum):
    """
    The keys the build reads, of the plan and of the entries of each of its lists.
    """

    PLAN = (
        ManifestKey.SCHEMA_VERSION,
        ManifestKey.IDENTIFIER,
        ManifestKey.TITLE,
        ManifestKey.DESCRIPTION,
        ManifestKey.DEFAULT_REPOSITORY,
        ManifestKey.TRACKING_ISSUE,
        ManifestKey.HANDED_OVER,
        ManifestKey.LANDED_ITEM_COUNT,
        ManifestKey.FOCUS,
        ManifestKey.EXPERIMENT,
        ManifestKey.WAVES,
        ManifestKey.TRACKS,
        ManifestKey.ITEMS,
    )
    ITEMS = (
        ManifestKey.IDENTIFIER,
        ManifestKey.TITLE,
        ManifestKey.BRANCH,
        ManifestKey.REPOSITORY,
        ManifestKey.PULL_REQUEST_NUMBER,
        ManifestKey.TRACK,
        ManifestKey.DEPENDS_ON,
        ManifestKey.EXTERNAL_DEPENDENCIES,
        ManifestKey.STATUS,
        ManifestKey.DIFFICULTY,
        ManifestKey.RECOMMENDED_MODEL,
        ManifestKey.KIND,
        ManifestKey.EXPERIMENT,
        ManifestKey.VERDICT,
        ManifestKey.FOCUS,
        ManifestKey.SIZE,
        ManifestKey.SESSION,
        ManifestKey.NOTES,
        ManifestKey.BLOCKERS,
        ManifestKey.SOURCES,
    )
    TRACKS = (
        ManifestKey.IDENTIFIER,
        ManifestKey.NAME,
        ManifestKey.WAVE,
    )
    WAVES = (
        ManifestKey.IDENTIFIER,
        ManifestKey.NAME,
    )

    def written_into(
        self, *, manifest: dict[str, Any], key: ManifestKey, written: Any
    ) -> dict[str, Any]:
        """
        :return: The manifest with *written* under the key of the plan, or of the first
            entry of the list.
        """
        if self is KeysRead.PLAN:
            return written_under(manifest, key.key, written)
        listed = ManifestKey[self.name].key
        first, *rest = manifest[listed]
        return {**manifest, listed: [written_under(first, key.key, written), *rest]}


def plan_of_its_own(number: int) -> dict[str, Any]:
    """
    :return: A readable plan of two items, one depending on the other, sharing no
        branch with another plan.
    """
    path = SitePlan.SECOND.directory / PlanDocument.MANIFEST
    content = PlanManifest.from_file(path=path).content
    (item,) = content[ManifestKey.ITEMS.key]
    item = {
        **item,
        ManifestKey.DEPENDS_ON.key: [],
        ManifestKey.BRANCH.key: f"branch-{number}",
    }
    dependent = {
        **item,
        ManifestKey.IDENTIFIER.key: "dependent",
        ManifestKey.BRANCH.key: f"dependent-branch-{number}",
        ManifestKey.DEPENDS_ON.key: [item[ManifestKey.IDENTIFIER.key]],
    }
    return {
        **content,
        ManifestKey.IDENTIFIER.key: f"plan-{number}",
        ManifestKey.ITEMS.key: [item, dependent],
    }


def depending_on_plans(
    *, number: int, place: KeysRead, key: ManifestKey, count: int
) -> dict[str, Any]:
    """
    :return: A readable plan whose first item depends on each of *count* other plans,
        as a whole, by the item rewritten and by its sibling, naming no item where
        what names it is rewritten.
    """
    entries = [f"plan-{other}/*" for other in range(count)]
    plan = plan_of_its_own(number)
    first, dependent = plan[ManifestKey.ITEMS.key]
    if key is not ManifestKey.ITEMS:
        renamed = (place, key) == (KeysRead.ITEMS, ManifestKey.IDENTIFIER)
        entries.extend(
            f"plan-{other}/{item[ManifestKey.IDENTIFIER.key]}"
            for other in range(count)
            for item in ((dependent,) if renamed else (first, dependent))
        )
    first = {**first, ManifestKey.DEPENDS_ON.key: entries}
    return {**plan, ManifestKey.ITEMS.key: [first, dependent]}


@pytest.mark.parametrize(
    ("place", "key"),
    [
        pytest.param(place, key, id=f"{place.name}-{key.key}")
        for place in KeysRead
        for key in place.value
    ],
)
def test_one_plans_value_leaves_the_good_plan_published(
    place: KeysRead,
    key: ManifestKey,
    pull_request_source: RecordedPullRequestSource,
    tmp_path: Path,
):
    """
    The build ends, and a plan depending on the others is on the site.
    """
    plans = {
        Path(f"plan-{number}") / PlanDocument.MANIFEST: yaml.safe_dump(
            place.written_into(
                manifest=plan_of_its_own(number), key=key, written=written
            )
        )
        for number, written in enumerate(a_value_of_each_kind())
    }
    good = depending_on_plans(number=len(plans), place=place, key=key, count=len(plans))
    plans[Path(good[ManifestKey.IDENTIFIER.key]) / PlanDocument.MANIFEST] = (
        yaml.safe_dump(good)
    )
    remotes = publish_registry(tmp_path / "remotes", plans)

    summary = hub_site_over(remotes, pull_request_source).build(
        output=tmp_path / "site"
    )

    (repository,) = summary.repositories
    assert good[ManifestKey.IDENTIFIER.key] in [
        published.id for published in repository.plans
    ]
