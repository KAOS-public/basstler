"""
A project's playbook holding only the session start's move of the local site's service.
"""

from __future__ import annotations

from basstler.plan_site.session_start_steps import LocalServiceUpdate
from basstler.playbook.playbook import Playbook

BASSTLER_PLAYBOOK = Playbook(components=(LocalServiceUpdate(),))
"""
The playbook the project runs basstler with.
"""
