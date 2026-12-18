"""
The Claude Code events a plugin hook runs on.
"""

from __future__ import annotations

from enum import StrEnum


class HookEvent(StrEnum):
    """
    The Claude Code events a plugin hook runs on, in the order the plugin lists them.
    """

    SESSION_START = "SessionStart"
    """
    A session starts or resumes.
    """

    STOP = "Stop"
    """
    A turn ends.
    """

    PRE_TOOL_USE = "PreToolUse"
    """
    A tool is about to run; the hook may allow, ask about or deny the call.
    """

    POST_TOOL_USE = "PostToolUse"
    """
    A tool has run; the hook may record what it did.
    """

    USER_PROMPT_SUBMIT = "UserPromptSubmit"
    """
    The user submitted a prompt; the hook may record it.
    """
