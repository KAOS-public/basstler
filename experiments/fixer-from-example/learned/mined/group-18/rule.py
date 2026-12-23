"""
A rule learned from 2 correction(s).
"""

from __future__ import annotations

from basstler.code_learning.rewrites import Rewrite, RewriteRule

RULE = RewriteRule(
    rewrites=(
        # Takes for granted that GIT has commit_at.
        Rewrite(
            before='GIT.run("rev-parse", UPSTREAM_REFERENCE)',
            after='GIT.commit_at(UPSTREAM_REFERENCE)',
            holes=('GIT', 'UPSTREAM_REFERENCE'),
            imports=(),
        ),
    )
)
