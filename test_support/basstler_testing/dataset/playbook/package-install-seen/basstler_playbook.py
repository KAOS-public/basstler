"""
A project's playbook of a step that changes something once, and of a check whose answer
an install of the package may change.
"""

from __future__ import annotations

from basstler.playbook.playbook import Playbook
from basstler.setup.package_steps import AbandonedEnvironmentRemoval

from basstler_testing.session_start_steps import FileCheck

BASSTLER_PLAYBOOK = Playbook(components=(AbandonedEnvironmentRemoval(), FileCheck()))
"""
The playbook the project runs basstler with.
"""
