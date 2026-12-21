"""
A project's playbook holding one gate, which refuses a commit skipping the hooks.
"""

from __future__ import annotations

from basstler.playbook.playbook import Playbook

from basstler_testing.tool_call_steps import HookSkippingCommitRefusalGate

BASSTLER_PLAYBOOK = Playbook((HookSkippingCommitRefusalGate(),))
"""
The playbook the project runs basstler with.
"""
