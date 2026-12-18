"""
What records a tool call that has run: the playbook's record steps for the called tool,
each writing down what the call did, so later steps decide from records.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from basstler.json_model import ValidatedJSONModel
from basstler.playbook.playbook import Playbook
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
