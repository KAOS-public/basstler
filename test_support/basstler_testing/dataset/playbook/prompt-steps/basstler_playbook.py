"""
A project's playbook whose prompt steps write down each prompt, and fail to write down
whom it came from.
"""

from __future__ import annotations

from basstler.playbook.playbook import Playbook

from basstler_testing.prompt_steps import PromptAuthorRecord, PromptTextRecord

BASSTLER_PLAYBOOK = Playbook((PromptTextRecord(), PromptAuthorRecord()))
"""
The playbook the project runs basstler with.
"""
