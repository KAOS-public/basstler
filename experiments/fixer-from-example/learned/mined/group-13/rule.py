"""
A rule learned from 2 correction(s).
"""

from __future__ import annotations

from basstler.code_learning.rewrites import Rewrite, RewriteRule

RULE = RewriteRule(
    rewrites=(
        Rewrite(
            before='"--no-tags"',
            after='GitOption.NO_TAGS',
            holes=(),
            imports=('from basstler.git.command_options import GitOption',),
        ),
    )
)
