"""
Tests for the site build over a plan naming a repository it cannot read.
"""

from __future__ import annotations

import shutil
from collections.abc import Callable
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


def depending_on_second(*, entry: str) -> dict[str, Any]:
    """
    :return: The first plan, its first item depending on the entry.
    """
    manifest = PlanSource.from_directory(directory=SitePlan.FIRST.directory).manifest
    first, *rest = manifest[ManifestKey.ITEMS.key]
    depends_on = [*first.get(ManifestKey.DEPENDS_ON.key, []), entry]
    items = [{**first, ManifestKey.DEPENDS_ON.key: depends_on}, *rest]
    return {**manifest, ManifestKey.ITEMS.key: items}


def second_without_dependencies() -> dict[str, Any]:
    """
    :return: The second plan, its items depending on nothing.
    """
    manifest = PlanSource.from_directory(directory=SitePlan.SECOND.directory).manifest
    items = [
        {**item, ManifestKey.DEPENDS_ON.key: []}
        for item in manifest[ManifestKey.ITEMS.key]
    ]
    return {**manifest, ManifestKey.ITEMS.key: items}


@pytest.mark.parametrize("named", ["item", "*"])
@pytest.mark.parametrize(
    "rewritten",
    [
        written_without_default_repository,
        written_with_empty_default_repository,
        written_with_item_repository_of_one_word,
    ],
)
def test_the_build_leaves_out_only_the_plan(
    rewritten: Callable[[dict[str, Any]], dict[str, Any]],
    named: str,
    site: RepositorySite,
    tmp_path: Path,
):
    """
    A plan depending on it is published.
    """
    second = second_without_dependencies()
    if named == "item":
        named = second[ManifestKey.ITEMS.key][0][ManifestKey.IDENTIFIER.key]
    plans = tmp_path / "plans"
    shutil.copytree(SitePlan.FIRST.directory, plans / SitePlan.FIRST)
    (plans / SitePlan.SECOND).mkdir()
    for plan, manifest in (
        (SitePlan.FIRST, depending_on_second(entry=f"{SitePlan.SECOND}/{named}")),
        (SitePlan.SECOND, rewritten(second)),
    ):
        TextFile(path=plans / plan / PlanDocument.MANIFEST).write(
            text=yaml.safe_dump(manifest)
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
