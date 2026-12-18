"""
A project's playbook whose record steps write down each shell command run, and fail to
write down a file read.
"""

from __future__ import annotations

from basstler.playbook.playbook import Playbook

from basstler_testing.record_steps import CommandRecord, FileReadRecord

BASSTLER_PLAYBOOK = Playbook((CommandRecord(), FileReadRecord()))
"""
The playbook the project runs basstler with.
"""
