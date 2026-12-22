"""
A project's playbook holding only the session start's steps that bring something up to
date, and a check, which answers.
"""

from __future__ import annotations

from basstler.maintenance.session_start_steps import DefaultBranchCatchUp
from basstler.plan_site.session_page import SessionPageReport
from basstler.playbook.playbook import Playbook
from basstler.setup.session_start_steps import PluginUpdatesReport
from basstler.upstream_reviews.session_start_steps import UpstreamReviewsActionUpdate

from basstler_testing.session_start_steps import Check

BASSTLER_PLAYBOOK = Playbook(
    components=(
        SessionPageReport(),
        PluginUpdatesReport(),
        UpstreamReviewsActionUpdate(),
        DefaultBranchCatchUp(),
        Check(line="answered"),
    )
)
"""
The playbook the project runs basstler with.
"""
