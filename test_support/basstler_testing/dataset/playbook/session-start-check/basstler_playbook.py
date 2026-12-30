"""
A project's playbook declaring one session-start check, which answers.
"""

from __future__ import annotations

from basstler.playbook.playbook import Playbook

from basstler_testing.session_start_steps import Check

BASSTLER_PLAYBOOK = Playbook(components=(Check(line="answered"),))
"""
The playbook the project runs basstler with.
"""
