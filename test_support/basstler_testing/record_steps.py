"""
Record steps a project's playbook module declares, which write down each shell command
run and cannot write down a file read.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from basstler.class_property import classproperty
from basstler.playbook.tool_result import ToolResult, ToolResultStep
from basstler.session_tool import BuiltInTool, SessionTool
from basstler.text_file import TextFile

from basstler_testing.tool_call_steps import ShellArguments

# %% the steps


@dataclass(frozen=True)
class CommandRecord(ToolResultStep):
    """
    Writes down each shell command run, one per line.
    """

    record: Path = Path("commands-run.txt")
    """
    The file holding the commands, relative to the project's root.
    """

    @classproperty
    def tools(cls) -> tuple[SessionTool, ...]:
        return (BuiltInTool.RUN_SHELL_COMMAND,)

    def run(self, project_root: Path, result: ToolResult) -> None:
        record = TextFile(project_root / self.record)
        earlier = record.read() if record.path.is_file() else ""
        command = ShellArguments.from_json(result.tool_input).command
        record.write(f"{earlier}{command}\n")


@dataclass(frozen=True)
class FileReadRecord(ToolResultStep):
    """
    Writes down a file read in a record the project does not keep.
    """

    @classproperty
    def tools(cls) -> tuple[SessionTool, ...]:
        return (BuiltInTool.READ_FILE,)

    def run(self, project_root: Path, result: ToolResult) -> None:
        raise LookupError("no record of the files the session read")
