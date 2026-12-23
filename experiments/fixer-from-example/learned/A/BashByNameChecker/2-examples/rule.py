"""
A rule learned from 2 correction(s).
"""

from __future__ import annotations

from basstler.code_learning.rewrites import Rewrite, RewriteRule

RULE = RewriteRule(
    rewrites=(
        Rewrite(
            before='subprocess.run(["bash", SCRIPT], env=ENVIRONMENT, **OTHERS)',
            after="subprocess.run(Bash.locate(environment=ENVIRONMENT).command(SCRIPT), env=ENVIRONMENT, **OTHERS)",
            holes=("SCRIPT", "ENVIRONMENT", "OTHERS"),
            imports=("from basstler.bash import Bash", "import subprocess"),
        ),
        Rewrite(
            before='["bash", SCRIPT]',
            after="Bash.locate(environment=os.environ).command(SCRIPT)",
            holes=("SCRIPT",),
            imports=("from basstler.bash import Bash", "import os"),
        ),
    )
)
