"""
What runs after a tool call: the playbook's record steps for the called tool, each
writing down what the call did, so later steps decide from records.

Usage:
    "${BASSTLER_PYTHON}" -m basstler.playbook.tool_result < <hook input>
"""

from __future__ import annotations

import importlib
import json
import os
import sys
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cyclopts import App

from basstler.exit_codes import StackExitCode
from basstler.json_model import ValidatedJSONModel
from basstler.locations import ClaudeCodeVariable
from basstler.playbook.playbook import Playbook, PlaybookFile
from basstler.playbook.step_failure import HookWarning, StepFailure
from basstler.playbook.tool_step import ToolStep, ToolSteps

# %% what Claude Code sends


class ToolResult(ValidatedJSONModel):
    """
    The input Claude Code gives a ``PostToolUse`` hook: a tool call that has run.
    """

    tool_name: str
    """
    The tool that ran.
    """

    tool_input: dict[str, Any]
    """
    The tool's arguments, which each step reads as the tool it records defines them.
    """

    tool_response: Any
    """
    What the tool returned, in the shape the tool defines.
    """


# %% the steps


@dataclass(frozen=True)
class ToolResultStep(ToolStep, ABC):
    """
    One record a playbook writes after a call of the tools it names.
    """

    @abstractmethod
    def run(self, project_root: Path, result: ToolResult) -> None:
        """
        Write down what the call did.

        :param project_root: The checkout the session works in.
        :param result: The tool call that has run.
        :raises Exception: Any error, which the user is warned of; the other steps still
            run.
        """


@dataclass(frozen=True)
class ToolResultRecord:
    """
    The record steps of a playbook.
    """

    playbook: Playbook
    """
    The playbook whose steps run.
    """

    @classmethod
    def record_hook_input(
        cls, project_root: Path, hook_input: str
    ) -> HookWarning | None:
        """
        :param project_root: The checkout the session works in.
        :param hook_input: What Claude Code wrote on the hook's standard input.
        :return: The warning that nothing was recorded, when the input or the playbook
            cannot be read; otherwise what :meth:`record` returns.
        """
        result = StepFailure.caught(
            "reading the tool result",
            lambda: ToolResult.from_json(json.loads(hook_input)),
        )
        if isinstance(result, StepFailure):
            return HookWarning.unrecorded((result,))
        playbook = StepFailure.caught(
            "reading the playbook", PlaybookFile(project_root).read
        )
        if isinstance(playbook, StepFailure):
            return HookWarning.unrecorded((playbook,))
        return cls(playbook).record(project_root, result)

    @property
    def steps(self) -> ToolSteps[ToolResultStep]:
        """
        The playbook's record steps for tool calls.
        """
        return ToolSteps(self.playbook.components_of(ToolResultStep))

    def record(self, project_root: Path, result: ToolResult) -> HookWarning | None:
        """
        Run every step for the tool that ran, in playbook order.

        :param project_root: The checkout the session works in.
        :param result: The tool call that has run.
        :return: The warning naming the steps that failed, ``None`` when none did.
        """
        outcomes = (
            StepFailure.caught(type(step).__name__, step.run, project_root, result)
            for step in self.steps.for_tool(result.tool_name)
        )
        return HookWarning.unrecorded(
            tuple(outcome for outcome in outcomes if isinstance(outcome, StepFailure))
        )


# %% the command line

app = App(help=__doc__)
"""
The command, which reads the hook input from standard input.
"""


@app.default
def record_tool_result() -> StackExitCode:
    """
    Run the project's record steps for the tool call that has run, and print the warning
    naming those that failed when any did.

    :return: :attr:`StackExitCode.SUCCESS`, also when a step failed.
    """
    project_root = Path(
        os.environ.get(ClaudeCodeVariable.PROJECT_DIRECTORY, Path.cwd())
    )
    warning = ToolResultRecord.record_hook_input(project_root, sys.stdin.read())
    if warning is not None:
        sys.stdout.write(json.dumps(warning.to_json()))
    return StackExitCode.SUCCESS


if __name__ == "__main__":
    # Under ``python -m`` this file runs as ``__main__``, a second copy of the module;
    # the playbook's steps subclass the classes of the module itself, so run its app.
    importlib.import_module(__spec__.name).app()
