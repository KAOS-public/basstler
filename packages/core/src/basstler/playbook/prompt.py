"""
What runs when the user submits a prompt: the playbook's prompt steps, each writing down
what was asked, so later steps decide from records.

Usage:
    "${BASSTLER_PYTHON}" -m basstler.playbook.prompt < <hook input>
"""

from __future__ import annotations

import importlib
import json
import os
import sys
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

from cyclopts import App

from basstler.exit_codes import StackExitCode
from basstler.json_model import ValidatedJSONModel
from basstler.locations import ClaudeCodeVariable
from basstler.playbook.component import PlaybookComponent
from basstler.playbook.hook_input import HookInput
from basstler.playbook.playbook import Playbook
from basstler.playbook.step_failure import HookWarning, StepFailure, UndoneWork

# %% what Claude Code sends


class SubmittedPrompt(ValidatedJSONModel):
    """
    The input Claude Code gives a ``UserPromptSubmit`` hook.
    """

    prompt: str
    """
    What the user wrote, as submitted.
    """


# %% the steps


@dataclass(frozen=True)
class PromptStep(PlaybookComponent, ABC):
    """
    One record a playbook writes of each prompt the user submits.
    """

    @abstractmethod
    def run(self, project_root: Path, prompt: SubmittedPrompt) -> None:
        """
        Write down what was asked.

        :param project_root: The checkout the session works in.
        :param prompt: The prompt submitted.
        :raises Exception: Any error, which the user is warned of; the other steps still
            run and the prompt goes through.
        """


@dataclass(frozen=True)
class PromptRecord:
    """
    The prompt steps of a playbook.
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
        read = HookInput.read(SubmittedPrompt, project_root, hook_input)
        if isinstance(read, StepFailure):
            return HookWarning.for_failures(UndoneWork.NOT_RECORDED, (read,))
        return cls(read.playbook).record(project_root, read.event_input)

    def record(self, project_root: Path, prompt: SubmittedPrompt) -> HookWarning | None:
        """
        Run every prompt step, in playbook order.

        :param project_root: The checkout the session works in.
        :param prompt: The prompt submitted.
        :return: The warning naming the steps that failed, ``None`` when none did.
        """
        outcomes = (
            StepFailure.caught(type(step).__name__, step.run, project_root, prompt)
            for step in self.playbook.components_of(PromptStep)
        )
        return HookWarning.for_failures(
            UndoneWork.NOT_RECORDED,
            tuple(outcome for outcome in outcomes if isinstance(outcome, StepFailure)),
        )


# %% the command line

app = App(help=__doc__)
"""
The command, which reads the hook input from standard input.
"""


@app.default
def record_prompt() -> StackExitCode:
    """
    Run the project's prompt steps for the prompt submitted, and print the warning
    naming those that failed when any did.

    :return: :attr:`StackExitCode.SUCCESS`, also when a step failed, so the prompt is
        never blocked.
    """
    project_root = Path(
        os.environ.get(ClaudeCodeVariable.PROJECT_DIRECTORY, Path.cwd())
    )
    warning = PromptRecord.record_hook_input(project_root, sys.stdin.read())
    if warning is not None:
        sys.stdout.write(json.dumps(warning.to_json()))
    return StackExitCode.SUCCESS


if __name__ == "__main__":
    # Under ``python -m`` this file runs as ``__main__``, a second copy of the module;
    # the playbook's steps subclass the classes of the module itself, so run its app.
    importlib.import_module(__spec__.name).app()
