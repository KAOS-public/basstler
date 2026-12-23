"""
A rule learned from 2 correction(s).
"""

from __future__ import annotations

from basstler.code_learning.rewrites import Rewrite, RewriteRule

RULE = RewriteRule(
    rewrites=(
        Rewrite(
            before='run_plan_updates_since(SCRATCH_REPO, PLAN_ID_2, "--since", SHA_BEFORE, **OTHERS)',
            after='run_plan_updates_since(SCRATCH_REPO, PLAN_ID_2, PlanUpdatesSinceOption.SINCE, SHA_BEFORE, **OTHERS)',
            holes=('SCRATCH_REPO', 'PLAN_ID_2', 'SHA_BEFORE', 'OTHERS'),
            imports=('from plan_updates_since_support import PlanUpdatesSinceOption',),
        ),
    )
)
