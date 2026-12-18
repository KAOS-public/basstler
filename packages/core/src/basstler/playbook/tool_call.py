"""
What runs before a tool call: the playbook's tool-call steps for the called tool, in
order, whose first refusal refuses the call.

Usage:
    "${BASSTLER_PYTHON}" -m basstler.playbook.tool_call < <hook input>
"""

from __future__ import annotations

import importlib
import json
import os
import sys
from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Any, Literal

from cyclopts import App
from pydantic import Field

from basstler.class_property import classproperty
from basstler.exit_codes import StackExitCode
from basstler.json_model import ValidatedJSONModel
from basstler.locations import ClaudeCodeVariable
from basstler.playbook.component import PlaybookComponent
from basstler.playbook.hook_event import HookEvent
from basstler.playbook.playbook import Playbook, PlaybookFile
from basstler.regular_expression import Anchor, RegularExpression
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

    @classmethod
    def answer_hook_input(
        cls, project_root: Path, hook_input: str
    ) -> ToolCallAnswer | None:
        """
        :param project_root: The checkout the session works in.
        :param hook_input: What Claude Code wrote on the hook's standard input.
        :return: The answer of the project playbook's steps; the user asked when the
            input or the playbook cannot be read.
        """
        try:
            call = ToolCall.from_json(json.loads(hook_input))
            check = cls(PlaybookFile(project_root).read())
        except (Exception, SystemExit) as error:  # a broken check asks, never allows
            return NotChecked.from_error("reading the tool-call steps", error).answer
        return check.answer(project_root, call)

    @property
    def matcher(self) -> str | None:
        """
        The tool names the steps check, as a Claude Code hook matcher matching exactly
        them; ``None`` when there is no step.
        """
        steps = self.playbook.components_of(ToolCallStep)
        tools = dict.fromkeys(tool for step in steps for tool in step.tools)
        if not tools:
            return None
        return str(
            RegularExpression.sequence(
                Anchor.LINE_START, RegularExpression.either(*tools), Anchor.LINE_END
            )
        )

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


# %% the command line

app = App(help=__doc__)
"""
The command, which reads the hook input from standard input.
"""


@app.default
def check_tool_call() -> StackExitCode:
    """
    Run the project's tool-call steps for the call about to run, and print the answer
    deciding it when one does.

    :return: :attr:`StackExitCode.SUCCESS`, also when nothing is printed.
    """
    project_root = Path(
        os.environ.get(ClaudeCodeVariable.PROJECT_DIRECTORY, Path.cwd())
    )
    answer = ToolCallCheck.answer_hook_input(project_root, sys.stdin.read())
    if answer is not None:
        sys.stdout.write(json.dumps(answer.to_json()))
    return StackExitCode.SUCCESS


if __name__ == "__main__":
    # Under ``python -m`` this file runs as ``__main__``, a second copy of the module;
    # the playbook's steps subclass the classes of the module itself, so run its app.
    importlib.import_module(__spec__.name).app()
