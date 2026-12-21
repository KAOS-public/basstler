"""
Tool-call steps the tool-call tests build playbooks from, which record that they ran.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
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

# %% steps checking the shell


@dataclass(frozen=True)
class RecordingShellStep(ToolCallStep):
    """
    A step checking shell commands, answering what it is given and recording its label
    each time it runs.
    """

    label: str
    """
    What tells it apart from the other steps.
    """

    runs: list[str] = field(default_factory=list, compare=False)
    """
    The labels of the steps run so far, in order, shared by the steps of one test.
    """

    answer: Refused | Allowed | None = None
    """
    What it answers: ``None`` to leave the call alone.
    """

    @classproperty
    def tools(cls) -> tuple[SessionTool, ...]:
        return (BuiltInTool.RUN_SHELL_COMMAND,)

    def run(self, project_root: Path, call: ToolCall) -> Refused | Allowed | None:
        self.runs.append(self.label)
        return self.answer


@dataclass(frozen=True)
class FailingShellStep(RecordingShellStep):
    """
    A step checking shell commands that cannot find the record it decides from.
    """

    def run(self, project_root: Path, call: ToolCall) -> Refused | Allowed | None:
        self.runs.append(self.label)
        raise LookupError("no record of the session's pull request")


@dataclass(frozen=True)
class MisansweringShellStep(RecordingShellStep):
    """
    A step checking shell commands that answers with something that decides nothing.
    """

    def run(self, project_root: Path, call: ToolCall) -> Refused | Allowed | None:
        self.runs.append(self.label)
        return "deny"


@dataclass(frozen=True)
class ExitingShellStep(RecordingShellStep):
    """
    A step checking shell commands that ends the process with the status Claude Code
    reads as blocking the call.
    """

    def run(self, project_root: Path, call: ToolCall) -> Refused | Allowed | None:
        self.runs.append(self.label)
        sys.exit(2)


# %% steps checking other tools


@dataclass(frozen=True)
class RecordingFileChangeStep(RecordingShellStep):
    """
    A step checking file edits and writes, recording its label each time it runs.
    """

    @classproperty
    def tools(cls) -> tuple[SessionTool, ...]:
        return (BuiltInTool.EDIT_FILE, BuiltInTool.WRITE_FILE)


class PatternLikeTool(SessionTool):
    """
    A tool whose name reads as a pattern matching every tool.
    """

    EVERY_TOOL = ".*"
    """
    Matches only itself as a tool name.
    """


@dataclass(frozen=True)
class PatternLikeToolStep(RecordingShellStep):
    """
    A step checking the tool whose name reads as a pattern.
    """

    @classproperty
    def tools(cls) -> tuple[SessionTool, ...]:
        return (PatternLikeTool.EVERY_TOOL,)


# %% gates


@dataclass(frozen=True)
class RefusingGate(ToolCallGate, RecordingShellStep):
    """
    A gate refusing every shell command.
    """

    @classproperty
    def refusal(cls) -> Refused:
        """
        What it answers.
        """
        return Refused("Wrong.", "Nothing runs.", "Run nothing.")

    def run(self, project_root: Path, call: ToolCall) -> Refused | None:
        return self.refusal


@dataclass(frozen=True)
class BrokenGate(ToolCallGate, RecordingShellStep):
    """
    A gate that cannot read its rule.
    """

    def run(self, project_root: Path, call: ToolCall) -> Refused | None:
        raise LookupError("no rule")
