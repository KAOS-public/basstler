"""
Tests for the site build over a plan naming a repository it cannot read.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
import yaml

from basstler.plan.dependencies import PlanDirectory
from basstler.plan.model import ManifestKey, PlanDocument
from basstler.plan_site.__main__ import PlanSource, RepositorySite
from basstler.text_file import TextFile
from basstler_testing.constants.site import SitePlan

# %% one plan among readable ones


def written_without_default_repository(manifest: dict[str, Any]) -> dict[str, Any]:
    """
    :return: The manifest with no ``default_repository``.
    """
    return {
        key: value
        for key, value in manifest.items()
        if key != ManifestKey.DEFAULT_REPOSITORY.key
    }


def written_with_empty_default_repository(
    manifest: dict[str, Any],
) -> dict[str, Any]:
    """
    :return: The manifest with an empty ``default_repository``.
    """
    return {**manifest, ManifestKey.DEFAULT_REPOSITORY.key: ""}


def written_with_item_repository_of_one_word(
    manifest: dict[str, Any],
) -> dict[str, Any]:
    """
    :return: The manifest with each item naming a repository without an owner.
    """
    items = [
        {**item, ManifestKey.REPOSITORY.key: "a-name-alone"}
        for item in manifest[ManifestKey.ITEMS.key]
    ]
    return {**manifest, ManifestKey.ITEMS.key: items}


@pytest.mark.parametrize(
    "rewritten",
    [
        written_without_default_repository,
        written_with_empty_default_repository,
        written_with_item_repository_of_one_word,
    ],
)
def test_the_build_leaves_out_only_the_plan(
    rewritten, site: RepositorySite, tmp_path: Path
):
    """
    The other plan is published.
    """
    plans = tmp_path / "plans"
    shutil.copytree(SitePlan.FIRST.directory, plans / SitePlan.FIRST)
    manifest = PlanSource.from_directory(directory=SitePlan.SECOND.directory).manifest
    manifest[ManifestKey.ITEMS.key] = [
        {**item, ManifestKey.DEPENDS_ON.key: []}
        for item in manifest[ManifestKey.ITEMS.key]
    ]
    (plans / SitePlan.SECOND).mkdir()
    TextFile(path=plans / SitePlan.SECOND / PlanDocument.MANIFEST).write(
        text=yaml.safe_dump(rewritten(manifest))
    )
    site.plans_directory = plans
    site.plan_directory = PlanDirectory(
        directory=plans, repository=site.notes.repository
    )

    repository = site.build(output=tmp_path / "site")

    assert [plan.id for plan in repository.plans] == [SitePlan.FIRST]
    assert [skipped.site_path for skipped in repository.skipped_plans] == [
        f"{site.notes.repository}/{SitePlan.SECOND}"
    ]
