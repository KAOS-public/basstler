"""
A project's playbook holding only the session start's check of the plan site's access.
"""

from __future__ import annotations

from basstler.plan_site.session_start_steps import SiteAccessCheck
from basstler.playbook.playbook import Playbook

BASSTLER_PLAYBOOK = Playbook(components=(SiteAccessCheck(),))
"""
The playbook the project runs basstler with.
"""
