"""
What runs when the user submits a prompt: the playbook's prompt steps, each writing down
what was asked, so later steps decide from records.

Usage:
    "${BASSTLER_PYTHON}" -m basstler.playbook.prompt < <hook input>
"""

from __future__ import annotations

from abc import ABC
from dataclasses import dataclass

from cyclopts import App

from basstler.json_model import ValidatedJSONModel
from basstler.playbook.record_step import RecordHook, RecordStep
from basstler.playbook.step_hook import StepHook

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
class PromptStep(RecordStep[SubmittedPrompt], ABC):
    """
    One record a playbook writes of each prompt the user submits.
    """


@dataclass(frozen=True)
class PromptRecord(RecordHook[SubmittedPrompt]):
    """
    The prompt steps a playbook runs when the user submits a prompt.
    """

    def steps_for(self, event_input: SubmittedPrompt) -> tuple[PromptStep, ...]:
        return self.playbook.components_of(PromptStep)


# %% the command line

app = App(help=__doc__)
"""
The command, which reads the hook input from standard input.
"""

app.default(PromptRecord.print_answer)

if __name__ == "__main__":
    StepHook.run_module(__spec__.name)
