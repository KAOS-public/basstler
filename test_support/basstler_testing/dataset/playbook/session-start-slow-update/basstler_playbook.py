"""
A project's playbook whose one step takes a while to write what the setup check reads.
"""

from __future__ import annotations

from basstler.playbook.playbook import Playbook

from basstler_testing.session_start_steps import SlowUpdate

BASSTLER_PLAYBOOK = Playbook(components=(SlowUpdate(line="written"),))
"""
The playbook the project runs basstler with.
"""
