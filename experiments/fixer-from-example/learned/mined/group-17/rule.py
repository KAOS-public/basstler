"""
A rule learned from 2 correction(s).
"""

from __future__ import annotations

from basstler.code_learning.rewrites import Rewrite, RewriteRule

RULE = RewriteRule(
    rewrites=(
        # Takes for granted that GIT has fetch.
        Rewrite(
            before='GIT.run("fetch", "--quiet", UPSTREAM_REMOTE, UPSTREAM_BASE)',
            after='GIT.fetch(UPSTREAM_REMOTE, UPSTREAM_BASE)',
            holes=('GIT', 'UPSTREAM_REMOTE', 'UPSTREAM_BASE'),
            imports=(),
        ),
    )
)
