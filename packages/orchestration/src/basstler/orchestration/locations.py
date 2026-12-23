"""
The files the orchestration names.
"""

from __future__ import annotations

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

    QUESTION_RECORD_TEMPLATE = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "question_record.md.jinja"
    )
    """
    What the user reads about a question a session went ahead of or waits for.
    """
