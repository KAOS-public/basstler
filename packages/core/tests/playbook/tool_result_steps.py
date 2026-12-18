"""
Record steps the tool-result tests build playbooks from, which record that they ran.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from basstler.class_property import classproperty
from basstler.playbook.tool_result import ToolResult, ToolResultStep
from basstler.session_tool import BuiltInTool, SessionTool

# %% steps recording shell commands


@dataclass(frozen=True)
class LabelledShellRecord(ToolResultStep):
    """
    A step recording shell commands by appending its label to the runs of its test.
    """

    label: str
    """
    What tells it apart from the other steps.
    """

    runs: list[str] = field(default_factory=list, compare=False)
    """
    The labels of the steps run so far, in order, shared by the steps of one test.
    """

    @classproperty
    def tools(cls) -> tuple[SessionTool, ...]:
        return (BuiltInTool.RUN_SHELL_COMMAND,)

    def run(self, project_root: Path, result: ToolResult) -> None:
        self.runs.append(self.label)


@dataclass(frozen=True)
class FailingShellRecord(LabelledShellRecord):
    """
    A step recording shell commands that cannot write its record.
    """

    def run(self, project_root: Path, result: ToolResult) -> None:
        self.runs.append(self.label)
        raise PermissionError("the record is read-only")


# %% steps recording other tools


@dataclass(frozen=True)
class LabelledFileChangeRecord(LabelledShellRecord):
    """
    A step recording file edits and writes by appending its label to the runs.
    """

    @classproperty
    def tools(cls) -> tuple[SessionTool, ...]:
        return (BuiltInTool.EDIT_FILE, BuiltInTool.WRITE_FILE)
