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

    SESSIONS_TEMPLATE = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "orchestrator_sessions.md.jinja"
    )
    """
    Where an orchestrator's sessions stand, as the command prints it.
    """

    ANSWERS_TEMPLATE = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "orchestrator_answers.md.jinja"
    )
    """
    The answers of the user an orchestrator has not handled, as the command prints them.
    """

    AGENTS_TEMPLATE = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "orchestrator_agents.md.jinja"
    )
    """
    The agents inside an orchestrator's session, as the command prints them.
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
