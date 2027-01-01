"""
A project's playbook of a step that takes a while to write what its only setup check
reads, and the setup verdict.
"""

from __future__ import annotations

from basstler.playbook.playbook import Playbook
from basstler.setup.session_start_steps import SetupVerdict

from basstler_testing.session_start_steps import SlowUpdate
from basstler_testing.setup_checks import WrittenUpdateCheck

BASSTLER_PLAYBOOK = Playbook(
    components=(SetupVerdict(), WrittenUpdateCheck(), SlowUpdate(line="written"))
)
"""
The playbook the project runs basstler with.
"""
