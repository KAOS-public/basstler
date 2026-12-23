"""
A rule learned from 2 correction(s).
"""

from __future__ import annotations

from basstler.code_learning.rewrites import Rewrite, RewriteRule

RULE = RewriteRule(
    rewrites=(
        Rewrite(
            before='a_stack_of_two_towers(approved=frozenset(APPROVED), **OTHERS)',
            after='a_stack_of_two_towers(approved=APPROVED, **OTHERS)',
            holes=('APPROVED', 'OTHERS'),
            imports=(),
        ),
    )
)
