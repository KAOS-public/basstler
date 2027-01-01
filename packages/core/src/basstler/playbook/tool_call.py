"""
How a hook decides a tool call: the answer Claude Code reads.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import Field

from basstler.json_model import ValidatedJSONModel
from basstler.playbook.hook_event import HookEvent

# %% what Claude Code expects


class PermissionDecision(StrEnum):
    """
    What a hook decides about a tool call.
    """

    ALLOW = "allow"
    """
    The tool runs without asking.
    """


class ToolCallPermission(ValidatedJSONModel):
    """
    The part of a hook's answer that decides the tool call.
    """

    decision: Annotated[PermissionDecision, Field(alias="permissionDecision")]
    """
    What is decided.
    """

    reason: Annotated[str, Field(alias="permissionDecisionReason")]
    """
    Why, as Claude Code shows it.
    """

    event: Annotated[Literal[HookEvent.PRE_TOOL_USE], Field(alias="hookEventName")] = (
        HookEvent.PRE_TOOL_USE
    )
    """
    The event the answer is for.
    """


class ToolCallAnswer(ValidatedJSONModel):
    """
    What a ``PreToolUse`` hook prints to decide a tool call.
    """

    permission: Annotated[ToolCallPermission, Field(alias="hookSpecificOutput")]
    """
    The decision, under the key Claude Code reads it from.
    """

    @classmethod
    def allowing(cls, *, reason: str) -> ToolCallAnswer:
        """
        :param reason: Why the call is safe to run, shown to the user.
        :return: The answer letting the call run without asking.
        """
        return cls(
            hookSpecificOutput=ToolCallPermission(
                permissionDecision=PermissionDecision.ALLOW,
                permissionDecisionReason=reason,
            )
        )
