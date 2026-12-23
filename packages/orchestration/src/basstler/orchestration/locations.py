"""
The files the orchestration names.
"""

from __future__ import annotations

from pathlib import Path

from basstler.locations import INSTALLED_PACKAGE, PathEnumeration, ShippedPath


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

    STANDING_TEMPLATE = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "orchestrator_standing.md.jinja"
    )
    """
    Where an orchestrator's sessions stand, as the command prints it.
    """


class OrchestrationStateLocation(PathEnumeration):
    """
    What the orchestration keeps between two commands, relative to the user's data
    directory.
    """

    ANSWER_MEMORIES = Path("basstler") / "answer-memories"
    """
    One file an orchestrator session, holding which answers of the user it handled.
    """
