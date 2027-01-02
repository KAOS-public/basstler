"""
Tests for :mod:`basstler.plan_site`: what a plan's fields may hold for its page to be
built.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import pytest

from basstler.plan.dependencies import PlanDirectory
from basstler.plan.model import ManifestKey, PlanDocument, PlanManifest
from basstler.plan_site.__main__ import RepositorySite
from basstler_testing.constants.site import SitePlan


def build_with(site: RepositorySite, root: Path, fields: dict[str, Any]) -> list[str]:
    """
    Build the site over one plan whose one item, not done, holds *fields*.

    :param site: The site to build.
    :param root: An empty directory for the plan and the site.
    :param fields: What the item holds besides, or in place of, the sample's.
    :return: The ids of the plans published.
    """
    path = SitePlan.SECOND.directory / PlanDocument.MANIFEST
    content = PlanManifest.from_file(path=path).content
    (item,) = content[ManifestKey.ITEMS.key]
    item = {**item, ManifestKey.DEPENDS_ON.key: [], **fields}
    plans = root / "plans"
    (plans / SitePlan.SECOND).mkdir(parents=True)
    PlanManifest(content={**content, ManifestKey.ITEMS.key: [item]}).write(
        path=plans / SitePlan.SECOND / PlanDocument.MANIFEST
    )
    site.plans_directory = plans
    site.plan_directory = PlanDirectory(
        directory=plans, repository=site.notes.repository
    )
    return [summary.id for summary in site.build(output=root / "site").plans]


@pytest.mark.parametrize(
    ("key", "written"),
    [
        (ManifestKey.IDENTIFIER, 5),
        (ManifestKey.IDENTIFIER, 1.1),
        (ManifestKey.IDENTIFIER, True),
        (ManifestKey.IDENTIFIER, date(2027, 1, 2)),
        (ManifestKey.SESSION, b"a session"),
        (ManifestKey.NOTES, b"notes"),
        (ManifestKey.PULL_REQUEST_NUMBER, -1),
        (ManifestKey.PULL_REQUEST_NUMBER, 1.5),
        (ManifestKey.PULL_REQUEST_NUMBER, True),
    ],
    ids=repr,
)
def test_a_plan_is_published_whatever_kind_the_page_can_show(
    site: RepositorySite, tmp_path: Path, key: ManifestKey, written: Any
):
    """
    None of these leaves its plan out.
    """
    assert build_with(site, tmp_path, {key.key: written}) == [SitePlan.SECOND]


@pytest.mark.parametrize(
    ("key", "written"),
    [
        (ManifestKey.IDENTIFIER, [1]),
        (ManifestKey.SESSION, []),
        (ManifestKey.SESSION, {}),
        (ManifestKey.REPOSITORY, 5),
        (ManifestKey.NOTES, 5),
        (ManifestKey.PULL_REQUEST_NUMBER, date(2027, 1, 2)),
    ],
    ids=repr,
)
def test_a_value_the_page_cannot_show_leaves_only_its_plan_out(
    site: RepositorySite, tmp_path: Path, key: ManifestKey, written: Any
):
    """
    The build goes on.
    """
    assert build_with(site, tmp_path, {key.key: written}) == []
