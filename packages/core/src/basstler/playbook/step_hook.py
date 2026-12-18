"""
The hook command running a playbook's steps of one kind on its event's input, and
printing what they answer.
"""

from __future__ import annotations

import importlib
import json
import os
import sys
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

from basstler.exit_codes import StackExitCode
from basstler.json_model import JSONSerializable, ValidatedJSONModel
from basstler.locations import ClaudeCodeVariable
from basstler.playbook.playbook import Playbook, PlaybookFile
from basstler.playbook.step_failure import StepFailure
from basstler.type_binding import TypeBinding


@dataclass(frozen=True)
class StepHook[EventInput: ValidatedJSONModel](TypeBinding, ABC):
    """
    The steps of one kind a playbook runs on a hook event, bound to the model of the
    event's input; each kind of step is run by a subclass.
    """

    playbook: Playbook
    """
    The playbook whose steps run.
    """

    @abstractmethod
    def answer(
        self, project_root: Path, event_input: EventInput
    ) -> JSONSerializable | None:
        """
        Run the steps on the event's input.

        :param project_root: The checkout the session works in.
        :param event_input: What Claude Code gave the hook.
        :return: What the hook prints, ``None`` for nothing.
        """

    @classmethod
    @abstractmethod
    def failure_answer(cls, failure: StepFailure) -> JSONSerializable:
        """
        :param failure: Why the input or the playbook could not be read.
        :return: What the hook prints instead of running any step.
        """

    @classmethod
    def answer_hook_input(
        cls, project_root: Path, hook_input: str
    ) -> JSONSerializable | None:
        """
        :param project_root: The checkout the session works in.
        :param hook_input: What Claude Code wrote on the hook's standard input.
        :return: What the project playbook's steps answer; :meth:`failure_answer` when
            the input or the playbook cannot be read.
        """
        input_model = cls.bound_type_argument(StepHook)
        event_input = StepFailure.caught(
            "reading the hook input",
            lambda: input_model.from_json(json.loads(hook_input)),
        )
        if isinstance(event_input, StepFailure):
            return cls.failure_answer(event_input)
        playbook = StepFailure.caught(
            "reading the playbook", PlaybookFile(project_root).read
        )
        if isinstance(playbook, StepFailure):
            return cls.failure_answer(playbook)
        return cls(playbook).answer(project_root, event_input)

    @classmethod
    def print_answer(cls) -> StackExitCode:
        """
        Run the project's steps on the hook input read from standard input, and print
        their answer when there is one.

        :return: :attr:`StackExitCode.SUCCESS`, also when nothing is printed.
        """
        project_root = Path(
            os.environ.get(ClaudeCodeVariable.PROJECT_DIRECTORY, Path.cwd())
        )
        answer = cls.answer_hook_input(project_root, sys.stdin.read())
        if answer is not None:
            sys.stdout.write(json.dumps(answer.to_json()))
        return StackExitCode.SUCCESS

    @staticmethod
    def run_module(module_name: str) -> None:
        """
        Run a step hook module's command as that module, not as the ``__main__`` copy
        ``python -m`` runs, whose classes the playbook's steps do not subclass.

        :param module_name: The module's full name.
        """
        importlib.import_module(module_name).app()
