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

    INBOX_TEMPLATE = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "orchestration_inbox.html"
    )
    """
    The page a person answers the matters of several boards from.
    """
