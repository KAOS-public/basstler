"""
A rule learned from 2 correction(s).
"""

from __future__ import annotations

from basstler.code_learning.rewrites import Rewrite, RewriteRule

RULE = RewriteRule(
    rewrites=(
        Rewrite(
            before='VALUE.report(VALUE_2, **OTHERS)',
            after='VALUE.report(VALUE_2, DeclaredReads(), **OTHERS)',
            holes=('VALUE', 'VALUE_2', 'OTHERS'),
            imports=('from basstler.suite_reads import DeclaredReads',),
        ),
    )
)
