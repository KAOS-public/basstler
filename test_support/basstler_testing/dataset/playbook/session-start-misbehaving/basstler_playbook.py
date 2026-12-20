"""
A project's playbook declaring a session-start step that prints, one that writes to
standard output's descriptor, a check that never answers and a check that answers.
"""

from __future__ import annotations

from basstler.playbook.playbook import Playbook

from basstler_testing.session_start_steps import (
    Check,
    OutputWritingStep,
    PrintingStep,
    WaitingCheck,
)

BASSTLER_PLAYBOOK = Playbook(
    (
        PrintingStep("printed"),
        OutputWritingStep("written"),
        WaitingCheck("never answered"),
        Check("answered"),
    )
)
"""
The playbook the project runs basstler with.
"""
