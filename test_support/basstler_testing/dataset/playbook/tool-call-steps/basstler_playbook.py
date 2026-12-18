"""
A project's playbook whose tool-call steps refuse a commit skipping the hooks, allow a
status query, and cannot check a file read.
"""

from __future__ import annotations

from basstler.playbook.playbook import Playbook

from basstler_testing.tool_call_steps import (
    FileReadCheck,
    HookSkippingCommitRefusal,
    StatusQueryAllowance,
)

BASSTLER_PLAYBOOK = Playbook(
    (HookSkippingCommitRefusal(), StatusQueryAllowance(), FileReadCheck())
)
"""
The playbook the project runs basstler with.
"""
