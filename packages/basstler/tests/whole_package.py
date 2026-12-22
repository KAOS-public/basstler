"""
The modules of every distribution of the workspace, for checks that cover the whole
package and so must not run where only some distributions are installed.
"""

from __future__ import annotations

from basstler.locations import PackageLocation
from basstler.package_layout import PackageModule, package_modules
from basstler.package_map import Distribution, PackageMap, Workspace


def distributions_not_installed(
    package_map: PackageMap, modules: tuple[PackageModule, ...]
) -> set[Distribution]:
    """
    :param package_map: The workspace's declared distributions.
    :param modules: The installed modules.
    :return: The distributions that ship modules none of which is installed.
    """
    installed = {
        claimed.distribution
        for claimed in (package_map.claiming(module=module.name) for module in modules)
        if claimed is not None
    }
    return {
        declaration.distribution
        for declaration in package_map.declarations
        if declaration.modules and declaration.distribution not in installed
    }


def whole_package_modules() -> tuple[PackageModule, ...]:
    """
    :return: Every installed module of the package.
    :raises AssertionError: If a distribution of the workspace is not installed, so a
        check over these modules would silently cover less than the whole package.
    """
    modules = package_modules()
    missing = distributions_not_installed(
        Workspace(root=PackageLocation.SOURCE_TREE.value).package_map, modules
    )
    assert missing == set(), (
        f"not installed here, so a whole-package check would skip them: {missing}"
    )
    return modules
