"""
A project's playbook whose step loading the personal notes fails.
"""

from __future__ import annotations

from pathlib import Path

from basstler.personal_notes.session_start_steps import (
    PersonalNotesLoading,
    SessionRulesLoading,
)
from basstler.playbook.playbook import Playbook
from basstler.playbook.session_start import StepReport


class FailingNotesLoading(PersonalNotesLoading):
    """
    Answers nothing.
    """

    def run(self, *, project_root: Path) -> StepReport:
        """
        :raises RuntimeError: Always.
        """
        raise RuntimeError("the notes were not read")


BASSTLER_PLAYBOOK = Playbook(components=(SessionRulesLoading(), FailingNotesLoading()))
"""
The playbook the project runs basstler with.
"""
