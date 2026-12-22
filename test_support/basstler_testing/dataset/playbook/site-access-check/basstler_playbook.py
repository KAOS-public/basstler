"""
A project's playbook holding only the session start's check that the session reaches the
repository the plan site is built in.
"""

from __future__ import annotations

from basstler.plan_site.session_start_steps import SiteAccessCheck
from basstler.playbook.playbook import Playbook

BASSTLER_PLAYBOOK = Playbook(components=(SiteAccessCheck(),))
"""
The playbook the project runs basstler with.
"""
