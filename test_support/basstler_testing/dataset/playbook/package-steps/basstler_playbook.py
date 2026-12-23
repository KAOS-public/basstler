"""
A project's playbook holding only the session start's step about the installed package.
"""

from __future__ import annotations

from basstler.playbook.playbook import Playbook
from basstler.setup.package_steps import ReleaseComparison

BASSTLER_PLAYBOOK = Playbook(components=(ReleaseComparison(),))
"""
The playbook the project runs basstler with.
"""
