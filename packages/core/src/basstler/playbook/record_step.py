"""
The playbook steps that write down what happened in a session, and the hook running
every one of them on its event, warning the user of those that failed.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

from basstler.json_model import ValidatedJSONModel
from basstler.playbook.component import PlaybookComponent
from basstler.playbook.step_failure import HookWarning, StepFailure, UndoneWork
from basstler.playbook.step_hook import StepHook

# %% the steps


@dataclass(frozen=True)
class RecordStep[EventInput: ValidatedJSONModel](PlaybookComponent, ABC):
    """
    One record a playbook writes of a hook event; each event it records is a subclass.
    """

    @abstractmethod
    def run(self, project_root: Path, event_input: EventInput) -> None:
        """
        Write down what happened.

        :param project_root: The checkout the session works in.
        :param event_input: What Claude Code gave the hook.
        :raises Exception: Any error, which the user is warned of; the other steps still
            run.
        """


# %% the hook


@dataclass(frozen=True)
class RecordHook[EventInput: ValidatedJSONModel](StepHook[EventInput], ABC):
    """
    The record steps a playbook runs on one hook event; each event is a subclass.
    """

    @abstractmethod
    def steps_for(self, event_input: EventInput) -> tuple[RecordStep[EventInput], ...]:
        """
        :param event_input: What Claude Code gave the hook.
        :return: The steps recording it, in playbook order.
        """

    def answer(self, project_root: Path, event_input: EventInput) -> HookWarning | None:
        """
        :return: The warning naming the steps that failed, ``None`` when none did; every
            step runs either way.
        """
        outcomes = (
            StepFailure.caught(type(step).__name__, step.run, project_root, event_input)
            for step in self.steps_for(event_input)
        )
        return HookWarning.for_failures(
            UndoneWork.NOT_RECORDED,
            tuple(outcome for outcome in outcomes if isinstance(outcome, StepFailure)),
        )

    @classmethod
    def failure_answer(cls, failure: StepFailure) -> HookWarning:
        """
        :return: The warning that nothing was recorded.
        """
        return HookWarning.for_failures(UndoneWork.NOT_RECORDED, (failure,))
