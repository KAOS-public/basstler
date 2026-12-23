"""
A rule learned from 4 correction(s).
"""

from __future__ import annotations

from basstler.code_learning.rewrites import Rewrite, RewriteRule

RULE = RewriteRule(
    rewrites=(
        Rewrite(
            before="os.path.relpath(PLANS, DIRECTORY)",
            after="Path(os.path.relpath(PLANS, DIRECTORY)).as_posix()",
            holes=("PLANS", "DIRECTORY"),
            imports=("from pathlib import Path", "import os"),
        ),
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
