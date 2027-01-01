"""
A project playbook holding only the session start's checks of GitHub.
"""

from __future__ import annotations

from basstler.github.contribution import GitHubContribution
from basstler.playbook.playbook import Playbook

BASSTLER_PLAYBOOK = Playbook(components=GitHubContribution.playbook_components)
"""
The playbook the project runs basstler with.
"""
