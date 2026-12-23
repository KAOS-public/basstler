"""
A project's playbook of a step that takes a while to write what the setup check reads,
and the setup verdict.
"""

from __future__ import annotations

from basstler.playbook.playbook import Playbook
from basstler.setup.session_start_steps import SetupVerdict

from basstler_testing.session_start_steps import SlowUpdate

BASSTLER_PLAYBOOK = Playbook(components=(SetupVerdict(), SlowUpdate(line="written")))
"""
The playbook the project runs basstler with.
"""
