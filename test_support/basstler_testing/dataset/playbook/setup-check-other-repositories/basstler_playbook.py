"""
A project's playbook whose only setup check also reports on two other repositories.
"""

from __future__ import annotations

from basstler.playbook.playbook import Playbook

from basstler_testing.setup_checks import RepositoriesCheck

BASSTLER_PLAYBOOK = Playbook(components=(RepositoriesCheck(),))
"""
The playbook the project runs basstler with.
"""
