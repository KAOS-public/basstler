"""
A rule learned from 2 correction(s).
"""

from __future__ import annotations

from basstler.code_learning.rewrites import Rewrite, RewriteRule

RULE = RewriteRule(
    rewrites=(
        # Takes for granted that GIT has contains.
        Rewrite(
            before='GIT.succeeds("merge-base", "--is-ancestor", FORK_COMMIT, UPSTREAM_COMMIT)',
            after='GIT.contains(FORK_COMMIT, UPSTREAM_COMMIT)',
            holes=('GIT', 'FORK_COMMIT', 'UPSTREAM_COMMIT'),
            imports=(),
        ),
    )
)
