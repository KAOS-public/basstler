"""
A rule learned from 2 correction(s).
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
        # Takes for granted that VALUE has as_posix.
        Rewrite(
            before="str(VALUE)",
            after="VALUE.as_posix()",
            holes=("VALUE",),
            imports=(),
        ),
    )
)
