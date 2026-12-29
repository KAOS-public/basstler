"""
A project's playbook holding only the session start's steps that bring something up to
date, the setup verdict with its checks, and a check, which answers.
"""

from __future__ import annotations

from basstler.maintenance.session_start_steps import DefaultBranchCatchUp
from basstler.plan_site.session_page import SessionPageReport
from basstler.playbook.playbook import DefaultPlaybook, Playbook
from basstler.setup.checks import SetupCheck
from basstler.setup.package_steps import (
    AbandonedEnvironmentRemoval,
    InstalledDependencies,
    ReleaseComparison,
)
from basstler.setup.session_start_steps import PluginUpdatesReport, SetupVerdict
from basstler.upstream_reviews.session_start_steps import UpstreamReviewsActionUpdate

from basstler_testing.session_start_steps import Check

BASSTLER_PLAYBOOK = Playbook(
    components=(
        SessionPageReport(),
        AbandonedEnvironmentRemoval(),
        InstalledDependencies(),
        ReleaseComparison(),
        PluginUpdatesReport(),
        SetupVerdict(),
        *DefaultPlaybook().components_of(kind=SetupCheck),
        UpstreamReviewsActionUpdate(),
        DefaultBranchCatchUp(),
        Check(line="answered"),
    )
)
"""
The playbook the project runs basstler with.
"""
