"""
What runs after a tool call: the playbook's record steps for the called tool, each
writing down what the call did, so later steps decide from records.

Usage:
    "${BASSTLER_PYTHON}" -m basstler.playbook.tool_result < <hook input>
"""

from __future__ import annotations

from abc import ABC
from dataclasses import dataclass
from typing import Any

from cyclopts import App

from basstler.json_model import ValidatedJSONModel
from basstler.playbook.record_step import RecordHook, RecordStep
from basstler.playbook.step_hook import StepHook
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
class ToolResultStep(ToolStep, RecordStep[ToolResult], ABC):
    """
    One record a playbook writes after a call of the tools it names.
    """


@dataclass(frozen=True)
class ToolResultRecord(RecordHook[ToolResult]):
    """
    The record steps a playbook runs after a tool call.
    """

    @property
    def steps(self) -> ToolSteps[ToolResultStep]:
        """
        The playbook's record steps for tool calls.
        """
        return ToolSteps(self.playbook.components_of(ToolResultStep))

    def steps_for(self, event_input: ToolResult) -> tuple[ToolResultStep, ...]:
        return self.steps.for_tool(event_input.tool_name)


# %% the command line

app = App(help=__doc__)
"""
The command, which reads the hook input from standard input.
"""

app.default(ToolResultRecord.print_answer)

if __name__ == "__main__":
    StepHook.run_module(__spec__.name)
