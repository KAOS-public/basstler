"""
What runs before a tool call: the playbook's tool-call steps for the called tool, in
order, whose first refusal refuses the call.

Usage:
    "${BASSTLER_PYTHON}" -m basstler.playbook.tool_call < <hook input>
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Any, Literal
from uuid import UUID

from cyclopts import App
from pydantic import Field, TypeAdapter

from basstler.class_property import classproperty
from basstler.json_model import ValidatedJSONModel
from basstler.playbook.gate_events import GateEvent, GateEventLog, GateOutcome
from basstler.playbook.hook_event import HookEvent
from basstler.playbook.session_state import SessionState
from basstler.playbook.step_failure import HookWarning, StepFailure, UndoneWork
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

    session_id: UUID | None = None
    """
    The session calling the tool, ``None`` where the input names none.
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

    warning: Annotated[str | None, Field(alias="systemMessage")] = None
    """
    What the user is told beside the decision, ``None`` for nothing.
    """

    def to_json(self) -> dict[str, Any]:
        """
        :meth:`ValidatedJSONModel.to_json`, without the warning where there is none.
        """
        return TypeAdapter(type(self)).dump_python(
            self, mode="json", by_alias=True, exclude_none=True
        )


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
        return f"{UndoneWork.NOT_CHECKED}: {self.failure.description}"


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
class ToolCallGate(ToolCallStep, ABC):
    """
    A step that only refuses calls, whose own error lets the call through with a warning
    instead of having the user asked.
    """

    @abstractmethod
    def run(self, project_root: Path, call: ToolCall) -> Refused | None:
        """
        :return: The refusal, ``None`` to leave the call to the other steps and the
            normal permission flow.
        """


@dataclass(frozen=True)
class ToolCallCheck(StepHook[ToolCall]):
    """
    The tool-call steps of a playbook.
    """

    sessions_directory: Path = field(
        default_factory=SessionState.user_sessions_directory
    )
    """
    The directory holding every session's state, where what the gates did is counted.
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

    def answer(
        self, project_root: Path, call: ToolCall
    ) -> ToolCallAnswer | HookWarning | None:
        """
        :return: The first refusal, after which no step runs; else the first step's
            failure to check; else the first allowance; ``None`` when no step answers.
            A gate that broke is warned of beside the decision, or alone without one.
        """
        answers: list[ToolCallAnswer] = []
        broken_gates: list[StepFailure] = []
        for step in self.steps.for_tool(call.tool_name):
            answer = self.step_answer(step, project_root, call)
            if isinstance(answer, StepFailure):
                broken_gates.append(answer)
                continue
            if answer is None:
                continue
            answers.append(answer)
            if answer.permission.decision is PermissionDecision.DENY:
                break
        warning = HookWarning.for_failures(UndoneWork.NOT_CHECKED, broken_gates)
        if not answers:
            return warning
        decided = min(answers, key=lambda answer: answer.permission.decision.precedence)
        if warning is None:
            return decided
        return ToolCallAnswer(decided.permission, warning.message)

    def step_answer(
        self, step: ToolCallStep, project_root: Path, call: ToolCall
    ) -> ToolCallAnswer | StepFailure | None:
        """
        :return: What *step* answers for *call*; when it raises, ends the process or
            answers with something deciding nothing, the failure of a gate, and the user
            asked for any other step.
        """
        answer = StepFailure.caught(
            type(step).__name__,
            lambda: ToolCallVerdict.answer_of(step.run(project_root, call)),
        )
        if isinstance(step, ToolCallGate) and answer is not None:
            StepFailure.caught("counting the gate", self.count, step, call, answer)
            return answer
        if isinstance(answer, StepFailure):
            return NotChecked(answer).answer
        return answer

    def count(
        self, gate: ToolCallGate, call: ToolCall, answer: ToolCallAnswer | StepFailure
    ) -> None:
        """
        Write down that *gate* refused *call* or broke, for a call naming its session.
        """
        if call.session_id is None:
            return
        broke = isinstance(answer, StepFailure)
        GateEventLog(SessionState(call.session_id, self.sessions_directory)).append(
            GateEvent(
                gate=type(gate).__name__,
                outcome=GateOutcome.BROKE if broke else GateOutcome.REFUSED,
                happened_at=datetime.now(UTC),
                cause=answer.cause if broke else None,
            )
        )


# %% the command line

app = App(help=__doc__)
"""
The command, which reads the hook input from standard input.
"""

app.default(ToolCallCheck.print_answer)

if __name__ == "__main__":
    StepHook.run_module(__spec__.name)
