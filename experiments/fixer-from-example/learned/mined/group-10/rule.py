"""
A rule learned from 2 correction(s).
"""

from __future__ import annotations

from basstler.code_learning.rewrites import Rewrite, RewriteRule

RULE = RewriteRule(
    rewrites=(
        Rewrite(
            before='SELF.run(VALUE, VALUE_2, "--max-count=1", *ARGUMENTS, **OTHERS)',
            after='SELF.run(VALUE, VALUE_2, GitOption.ONE_COMMIT, *ARGUMENTS, **OTHERS)',
            holes=('SELF', 'VALUE', 'VALUE_2', 'OTHERS', 'ARGUMENTS'),
            imports=('from basstler.git.command_options import GitOption',),
        ),
    )
)
