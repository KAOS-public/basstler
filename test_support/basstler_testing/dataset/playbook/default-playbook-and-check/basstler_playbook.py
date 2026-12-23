"""
A project's playbook holding everything the installed distributions contribute, and one
session-start check, which answers.
"""

from __future__ import annotations

from basstler.playbook.playbook import DefaultPlaybook, Playbook

from basstler_testing.session_start_steps import Check

BASSTLER_PLAYBOOK = Playbook(
    components=(*DefaultPlaybook().components, Check(line="answered"))
)
"""
The playbook the project runs basstler with.
"""
