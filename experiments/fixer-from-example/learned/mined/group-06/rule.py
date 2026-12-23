"""
A rule learned from 2 correction(s).
"""

from __future__ import annotations

from basstler.code_learning.rewrites import Rewrite, RewriteRule

RULE = RewriteRule(
    rewrites=(
        Rewrite(
            before='(SELF.run(VALUE, "-r",\n    *ARGUMENTS, **OTHERS))',
            after='SELF.run(VALUE, GitOption.RECURSIVE, *ARGUMENTS, **OTHERS)',
            holes=('SELF', 'VALUE', 'OTHERS', 'ARGUMENTS'),
            imports=('from basstler.git.command_options import GitOption',),
        ),
    )
)
