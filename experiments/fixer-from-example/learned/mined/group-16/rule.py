"""
A rule learned from 2 correction(s).
"""

from __future__ import annotations

from basstler.code_learning.rewrites import Rewrite, RewriteRule

RULE = RewriteRule(
    rewrites=(
        Rewrite(
            before='dataclass',
            after='dataclass(frozen=True)',
            holes=(),
            imports=('from dataclasses import dataclass',),
        ),
    )
)
