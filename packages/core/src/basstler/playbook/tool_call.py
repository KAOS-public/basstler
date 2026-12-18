"""
What runs before a tool call: the playbook's tool-call steps for the called tool, in
order, whose first refusal refuses the call.

Usage:
    "${BASSTLER_PYTHON}" -m basstler.playbook.tool_call < <hook input>
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Any, Literal

from cyclopts import App
from pydantic import Field

from basstler.class_property import classproperty
from basstler.json_model import ValidatedJSONModel
from basstler.playbook.hook_event import HookEvent
from basstler.playbook.step_failure import StepFailure
from basstler.playbook.step_hook import StepHook
from basstler.playbook.tool_step import ToolStep, ToolSteps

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

    @staticmethod
    def answer_of(verdict: ToolCallVerdict | None) -> ToolCallAnswer | None:
        """
        :return: The answer *verdict* prints, ``None`` for no verdict.
        """
        return None if verdict is None else verdict.answer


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

    failure: StepFailure
    """
    What kept the call from being checked.
    """

    @classproperty
    def decision(cls) -> PermissionDecision:
        return PermissionDecision.ASK

    @property
    def reason(self) -> str:
        return f"not checked: {self.failure.description}"


# %% the steps


@dataclass(frozen=True)
class ToolCallStep(ToolStep, ABC):
    """
    One check a playbook makes before a call of the tools it names.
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
class ToolCallCheck(StepHook[ToolCall]):
    """
    The tool-call steps of a playbook.
    """

    @classmethod
    def failure_answer(cls, failure: StepFailure) -> ToolCallAnswer:
        """
        :return: The user asked, told what was not checked.
        """
        return NotChecked(failure).answer

    @property
    def steps(self) -> ToolSteps[ToolCallStep]:
        """
        The playbook's tool-call steps.
        """
        return ToolSteps(self.playbook.components_of(ToolCallStep))

    def answer(self, project_root: Path, call: ToolCall) -> ToolCallAnswer | None:
        """
        :return: The first refusal, after which no step runs; else the first step's
            failure to check; else the first allowance; ``None`` when no step answers.
        """
        answers: list[ToolCallAnswer] = []
        for step in self.steps.for_tool(call.tool_name):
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
        :return: What *step* answers for *call*; the user asked when it raises, ends the
            process or answers with something deciding nothing.
        """
        answer = StepFailure.caught(
            type(step).__name__,
            lambda: ToolCallVerdict.answer_of(step.run(project_root, call)),
        )
        if isinstance(answer, StepFailure):
            return NotChecked(answer).answer
        return answer


# %% the command line

app = App(help=__doc__)
"""
The command, which reads the hook input from standard input.
"""

app.default(ToolCallCheck.print_answer)

if __name__ == "__main__":
    StepHook.run_module(__spec__.name)
