"""
A project's playbook holding only a session-start step with a section of the local
instructions.
"""

from __future__ import annotations

from basstler.playbook.playbook import Playbook
from basstler_testing.session_start_steps import InstructingStep

BASSTLER_PLAYBOOK = Playbook(components=(InstructingStep(section="the rules\n"),))
"""
The playbook the project runs basstler with.
"""
