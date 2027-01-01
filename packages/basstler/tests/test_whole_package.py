"""
Tests that the checks over the whole package see every distribution of the workspace.
"""

from __future__ import annotations

import pytest

from basstler.locations import PackageLocation
from basstler.package_layout import package_modules
from basstler.package_map import Distribution, PackageMap, Workspace

from .whole_package import distributions_not_installed, whole_package_modules

# %% the workspace's map


@pytest.fixture
def package_map() -> PackageMap:
    """
    :return: The map this checkout's distributions declare.
    """
    return Workspace(root=PackageLocation.SOURCE_TREE.value).package_map


def test_every_module_of_the_package_is_claimed(package_map):
    """
    Every installed module sits in the part of ``basstler`` of a distribution of the
    workspace.
    """
    unclaimed = [
        module.name
        for module in whole_package_modules()
        if package_map.claiming(module=module.name) is None
    ]

    assert unclaimed == []


# %% every distribution installed


def test_the_whole_package_checks_see_every_distribution(package_map):
    """
    The suite running the whole-package checks installs every distribution that ships
    modules.
    """
    assert distributions_not_installed(package_map, package_modules()) == set()


def test_an_environment_holding_only_core_misses_every_other_distribution(
    package_map,
):
    """
    Core's own environment, which held the whole-package checks before, installs none of
    the other distributions' modules.
    """
    core_modules = tuple(
        module
        for module in package_modules()
        if package_map.claiming(module=module.name).distribution is Distribution.CORE
    )

    assert distributions_not_installed(package_map, core_modules) == {
        declaration.distribution
        for declaration in package_map.declarations
        if declaration.modules and declaration.distribution is not Distribution.CORE
    }
