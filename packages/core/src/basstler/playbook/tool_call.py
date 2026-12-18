"""
What decides a tool call: the playbook's tool-call steps for the called tool, run in
order, and the answer a hook prints for them.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field

from basstler.class_property import classproperty
from basstler.json_model import ValidatedJSONModel
from basstler.playbook.component import PlaybookComponent
from basstler.playbook.hook_event import HookEvent
from basstler.playbook.playbook import Playbook
from basstler.session_tool import SessionTool

# %% what Claude Code sends


class ToolCall(ValidatedJSONModel):
    """
    The input Claude Code gives a ``PreToolUse`` hook.
    """

    tool_name: str
    """
    The tool about to run.
    """

    tool_input: dict[str, Any]
    """
    The tool's arguments, which each step reads as the tool it checks defines them.
    """


# %% what Claude Code expects


class PermissionDecision(StrEnum):
    """
    What a hook decides about a tool call, the decision that wins over the others first.
    """

    DENY = "deny"
    """
    The tool does not run, and Claude is told the reason.
    """

    ASK = "ask"
    """
    The user is asked whether the tool runs, and shown the reason.
    """

    ALLOW = "allow"
    """
    The tool runs without asking.
    """

    @property
    def precedence(self) -> int:
        """
        Where the decision ranks among those of several answers, the winning one lowest.
        """
        return tuple(PermissionDecision).index(self)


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
    Why, shown to Claude for a refusal and to the user otherwise.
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


@dataclass(frozen=True)
class Refused(ToolCallVerdict):
    """
    A step's answer refusing the call, telling Claude what to do instead.
    """

    problem: str
    """
    What is wrong with the call, as a sentence.
    """

    broken_rule: str
    """
    The rule the call breaks, as a sentence.
    """

    correction: str
    """
    What Claude does instead, as a sentence.
    """

    @classproperty
    def decision(cls) -> PermissionDecision:
        return PermissionDecision.DENY

    @property
    def reason(self) -> str:
        return (
            f"{self.problem} This breaks the rule: {self.broken_rule} "
            f"Instead: {self.correction}"
        )


@dataclass(frozen=True)
class NotChecked(ToolCallVerdict):
    """
    The answer for a call a step could not check, which has the user asked.
    """

    failure: str
    """
    What kept the call from being checked.
    """

    @classmethod
    def from_error(cls, subject: str, error: BaseException) -> NotChecked:
        """
        :param subject: What failed, such as a step's class name.
        :param error: What it raised.
        :return: The answer naming both.
        """
        return cls(f"{subject} raised {type(error).__name__}: {error}")

    @classproperty
    def decision(cls) -> PermissionDecision:
        return PermissionDecision.ASK

    @property
    def reason(self) -> str:
        return f"not checked: {self.failure}"


# %% the steps


@dataclass(frozen=True)
class ToolCallStep(PlaybookComponent, ABC):
    """
    One check a playbook makes before a call of the tools it names.
    """

    @classproperty
    @abstractmethod
    def tools(cls) -> tuple[SessionTool, ...]:
        """
        The tools whose calls the step checks.
        """

    @abstractmethod
    def run(self, project_root: Path, call: ToolCall) -> Refused | Allowed | None:
        """
        :param project_root: The checkout the session works in.
        :param call: The tool call about to run.
        :return: The refusal or allowance deciding the call, ``None`` to leave it to the
            other steps and the normal permission flow.
        :raises Exception: Any error, which has the user asked instead of the call
            allowed.
        """


@dataclass(frozen=True)
class ToolCallCheck:
    """
    The tool-call steps of a playbook.
    """

    playbook: Playbook
    """
    The playbook whose steps run.
    """

    def steps_for(self, tool_name: str) -> tuple[ToolCallStep, ...]:
        """
        :param tool_name: The tool about to run.
        :return: The steps checking its calls, in playbook order.
        """
        return tuple(
            step
            for step in self.playbook.components_of(ToolCallStep)
            if tool_name in step.tools
        )

    def answer(self, project_root: Path, call: ToolCall) -> ToolCallAnswer | None:
        """
        Run the steps for the called tool up to the first refusal.

        :param project_root: The checkout the session works in.
        :param call: The tool call about to run.
        :return: The first refusal, else the first step's failure to check, else the
            first allowance; ``None`` when no step answers.
        """
        answers: list[ToolCallAnswer] = []
        for step in self.steps_for(call.tool_name):
            answer = self.step_answer(step, project_root, call)
            if answer is None:
                continue
            if answer.permission.decision is PermissionDecision.DENY:
                return answer
            answers.append(answer)
        return min(
            answers,
            key=lambda answer: answer.permission.decision.precedence,
            default=None,
        )

    @staticmethod
    def step_answer(
        step: ToolCallStep, project_root: Path, call: ToolCall
    ) -> ToolCallAnswer | None:
        """
        :return: What *step* answers for *call*; the user asked when it raises or
            answers with something deciding nothing.
        """
        try:
            verdict = step.run(project_root, call)
            return None if verdict is None else verdict.answer
        except (Exception, SystemExit) as error:  # a step that cannot check asks
            return NotChecked.from_error(type(step).__name__, error).answer
