"""
A rule learned from 1 correction(s).
"""

from __future__ import annotations

from basstler.code_learning.rewrites import Rewrite, RewriteRule

RULE = RewriteRule(
    rewrites=(
        Rewrite(
            before='["bash", SCRIPT]',
            after="Bash.locate(environment=os.environ).command(SCRIPT)",
            holes=("SCRIPT",),
            imports=("from basstler.bash import Bash", "import os"),
        ),
    )
)
