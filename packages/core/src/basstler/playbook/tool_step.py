"""
The playbook steps that run for calls of the tools they name, and the hook matcher
selecting those calls.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from basstler.class_property import classproperty
from basstler.playbook.component import PlaybookComponent
from basstler.regular_expression import Anchor, RegularExpression
from basstler.session_tool import SessionTool

# %% the steps


@dataclass(frozen=True)
class ToolStep(PlaybookComponent, ABC):
    """
    A step that runs for calls of the tools it names; each hook event it runs on is a
    subclass.
    """

    @classproperty
    @abstractmethod
    def tools(cls) -> tuple[SessionTool, ...]:
        """
        The tools whose calls the step runs for.
        """


@dataclass(frozen=True)
class ToolSteps[StepType: ToolStep]:
    """
    The steps of one kind a playbook holds, by the tools they run for.
    """

    steps: tuple[StepType, ...]
    """
    The steps, in playbook order.
    """

    @property
    def matcher(self) -> str | None:
        """
        The tool names the steps run for, as a Claude Code hook matcher matching exactly
        them; ``None`` when there is no step.
        """
        tools = dict.fromkeys(tool for step in self.steps for tool in step.tools)
        if not tools:
            return None
        return str(
            RegularExpression.sequence(
                Anchor.LINE_START, RegularExpression.either(*tools), Anchor.LINE_END
            )
        )

    def for_tool(self, tool_name: str) -> tuple[StepType, ...]:
        """
        :param tool_name: The tool called.
        :return: The steps running for its calls, in playbook order.
        """
        return tuple(step for step in self.steps if tool_name in step.tools)
