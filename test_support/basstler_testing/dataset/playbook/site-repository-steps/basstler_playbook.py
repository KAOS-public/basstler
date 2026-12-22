"""
A project's playbook holding only the session start's steps about the repository the
plan site is built in.
"""

from __future__ import annotations

from basstler.plan_site.session_start_steps import (
    MergeWorkflowCleanup,
    SiteAccessCheck,
    SiteWorkflowUpdate,
)
from basstler.playbook.playbook import Playbook

BASSTLER_PLAYBOOK = Playbook(
    components=(SiteWorkflowUpdate(), MergeWorkflowCleanup(), SiteAccessCheck())
)
"""
The playbook the project runs basstler with.
"""
