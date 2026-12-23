"""
A rule learned from 2 correction(s).
"""

from __future__ import annotations

from basstler.code_learning.rewrites import Rewrite, RewriteRule

RULE = RewriteRule(
    rewrites=(
        Rewrite(
            before='"cram2-link-sent"',
            after='PROMOTION_LINK_LABEL',
            holes=(),
            imports=('from maintenance import PROMOTION_LINK_LABEL',),
        ),
    )
)
