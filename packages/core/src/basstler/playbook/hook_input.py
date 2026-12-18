"""
What a hook command reads before its playbook's steps run: the event's input and the
project's playbook.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from basstler.json_model import ValidatedJSONModel
from basstler.playbook.playbook import Playbook, PlaybookFile
from basstler.playbook.step_failure import StepFailure


@dataclass(frozen=True)
class HookInput[EventInput: ValidatedJSONModel]:
    """
    The input Claude Code gave a hook, and the playbook whose steps it runs.
    """

    event_input: EventInput
    """
    What Claude Code wrote on the hook's standard input, parsed.
    """

    playbook: Playbook
    """
    The project's playbook.
    """

    @classmethod
    def read(
        cls, input_model: type[EventInput], project_root: Path, text: str
    ) -> HookInput[EventInput] | StepFailure:
        """
        :param input_model: The model of the event's input.
        :param project_root: The checkout the session works in.
        :param text: What Claude Code wrote on the hook's standard input.
        :return: Both read, or the failure of the first that cannot be.
        """
        event_input = StepFailure.caught(
            "reading the hook input",
            lambda: input_model.from_json(json.loads(text)),
        )
        if isinstance(event_input, StepFailure):
            return event_input
        playbook = StepFailure.caught(
            "reading the playbook", PlaybookFile(project_root).read
        )
        if isinstance(playbook, StepFailure):
            return playbook
        return cls(event_input, playbook)
