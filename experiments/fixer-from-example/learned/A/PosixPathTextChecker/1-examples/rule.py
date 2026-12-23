"""
A rule learned from 1 correction(s).
"""

from __future__ import annotations

from basstler.code_learning.rewrites import Rewrite, RewriteRule

RULE = RewriteRule(
    rewrites=(
        # Takes for granted that PARENT has as_posix.
        Rewrite(
            before='f"{PARENT} is missing"',
            after='f"{PARENT.as_posix()} is missing"',
            holes=("PARENT",),
            imports=(),
        ),
    )
)
