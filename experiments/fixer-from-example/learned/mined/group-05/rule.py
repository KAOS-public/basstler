"""
A rule learned from 2 correction(s).
"""

from __future__ import annotations

from basstler.code_learning.rewrites import Rewrite, RewriteRule

RULE = RewriteRule(
    rewrites=(
        Rewrite(
            before='SELF.attempt(VALUE, "--verify", VALUE_2, REFERENCE, **OTHERS)',
            after='SELF.attempt(VALUE, GitOption.VERIFY, VALUE_2, REFERENCE, **OTHERS)',
            holes=('SELF', 'VALUE', 'VALUE_2', 'REFERENCE', 'OTHERS'),
            imports=('from basstler.git.command_options import GitOption',),
        ),
    )
)
