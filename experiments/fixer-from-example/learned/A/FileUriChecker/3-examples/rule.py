"""
A rule learned from 3 correction(s).
"""

from __future__ import annotations

from basstler.code_learning.rewrites import Rewrite, RewriteRule

RULE = RewriteRule(
    rewrites=(
        # Takes for granted that REMOTE has as_uri.
        Rewrite(
            before='f"file://{REMOTE}"',
            after="REMOTE.as_uri()",
            holes=("REMOTE",),
            imports=(),
        ),
    )
)
