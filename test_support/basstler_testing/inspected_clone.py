"""
A scratch repository as the setup checks take it.
"""

from __future__ import annotations

from basstler.plugin_root import PluginRoot
from basstler.setup.report import InspectedClone

from basstler_testing.scratch_repository import ScratchRepository


def clone_of(
    repository: ScratchRepository, *, has_fetched_notes: bool = False
) -> InspectedClone:
    """
    :param repository: The repository to check.
    :param has_fetched_notes: Whether it fetched its notes just before.
    :return: The repository as the checks take it.
    """
    return InspectedClone(
        project_root=repository.project_root,
        plugin_root=PluginRoot(directory=repository.plugin_root),
        has_fetched_notes=has_fetched_notes,
    )
