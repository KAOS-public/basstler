"""
Tool-call steps a project's playbook module declares, which refuse a commit skipping the
hooks, allow a status query, and cannot check a file read.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from basstler.class_property import classproperty
from basstler.playbook.tool_call import (
    Allowed,
    Refused,
    ToolCall,
    ToolCallGate,
    ToolCallStep,
)
from basstler.session_tool import BuiltInTool, SessionTool
from basstler.shell_command import ShellArguments

# %% the steps


@dataclass(frozen=True)
class HookSkippingCommitRefusal(ToolCallStep):
    """
    Refuses a commit that skips the repository's hooks.
    """

    @classproperty
    def tools(cls) -> tuple[SessionTool, ...]:
        return (BuiltInTool.RUN_SHELL_COMMAND,)

    def run(self, project_root: Path, call: ToolCall) -> Refused | Allowed | None:
        if "--no-verify" not in ShellArguments.from_json(call.tool_input).command:
            return None
        return Refused(
            "The commit skips the repository's hooks.",
            "Every commit runs the pre-commit hooks.",
            'Commit again without "--no-verify".',
        )


@dataclass(frozen=True)
class StatusQueryAllowance(ToolCallStep):
    """
    Allows asking for the working tree's status.
    """

    @classproperty
    def tools(cls) -> tuple[SessionTool, ...]:
        return (BuiltInTool.RUN_SHELL_COMMAND,)

    def run(self, project_root: Path, call: ToolCall) -> Refused | Allowed | None:
        if ShellArguments.from_json(call.tool_input).command != "git status":
            return None
        return Allowed("it only reads the working tree")


@dataclass(frozen=True)
class FileReadCheck(ToolCallStep):
    """
    Checks a file read against a record the project does not keep.
    """

    @classproperty
    def tools(cls) -> tuple[SessionTool, ...]:
        return (BuiltInTool.READ_FILE,)

    def run(self, project_root: Path, call: ToolCall) -> Refused | Allowed | None:
        raise LookupError("no record of the files the session may read")


@dataclass(frozen=True)
class HookSkippingCommitRefusalGate(HookSkippingCommitRefusal, ToolCallGate):
    """
    :class:`HookSkippingCommitRefusal` as a gate.
    """
