"""
The files the orchestration names.
"""

from __future__ import annotations

from basstler.locations import (
    INSTALLED_PACKAGE,
    PathEnumeration,
    ProjectFile,
    ProjectLocation,
    ShippedPath,
)


class OrchestrationLocation(PathEnumeration):
    """
    The files the orchestration reads beside its modules.
    """

    DELEGATION_TEMPLATE = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "orchestration_delegation.md.jinja"
    )
    """
    The user's delegation to an orchestrator session, as a child session's system prompt
    carries it.
    """


class OrchestrationProjectLocation(ProjectFile):
    """
    The files of a project's notes branch the orchestration reads and writes.
    """

    MODE_SETTING = ProjectLocation.PLANS / "_orchestration-mode.yaml"
    """
    The mode the repository's orchestrations run in when a command names none.
    """
