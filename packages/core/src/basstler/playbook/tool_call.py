"""
How a hook decides a tool call: the answer Claude Code reads, and the answers that make
it.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import Field

from basstler.class_property import classproperty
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


# %% what a step answers


@dataclass(frozen=True)
class ToolCallVerdict(ABC):
    """
    An answer deciding a tool call.
    """

    @classproperty
    @abstractmethod
    def decision(cls) -> PermissionDecision:
        """
        What the answer decides.
        """

    @property
    @abstractmethod
    def reason(self) -> str:
        """
        Why, as Claude Code shows it.
        """

    @property
    def answer(self) -> ToolCallAnswer:
        """
        The answer as the hook prints it.
        """
        return ToolCallAnswer(ToolCallPermission(self.decision, self.reason))


@dataclass(frozen=True)
class Allowed(ToolCallVerdict):
    """
    A step's answer letting the call run without asking.
    """

    justification: str
    """
    Why the call is safe to run, shown to the user.
    """

    @classproperty
    def decision(cls) -> PermissionDecision:
        return PermissionDecision.ALLOW

    @property
    def reason(self) -> str:
        return self.justification
