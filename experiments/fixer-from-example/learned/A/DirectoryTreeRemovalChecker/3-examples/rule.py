"""
A rule learned from 3 correction(s).
"""

from __future__ import annotations

from basstler.code_learning.rewrites import Rewrite, RewriteRule

RULE = RewriteRule(
    rewrites=(
        Rewrite(
            before="shutil.rmtree(ROOT, ignore_errors=IGNORE_NON_PERMISSION_ERRORS)",
            after="DirectoryTree(root=ROOT, ignore_non_permission_errors=IGNORE_NON_PERMISSION_ERRORS).remove()",
            holes=("ROOT", "IGNORE_NON_PERMISSION_ERRORS"),
            imports=(
                "from basstler.directory_tree import DirectoryTree",
                "import shutil",
            ),
        ),
        Rewrite(
            before="shutil.rmtree(ROOT)",
            after="DirectoryTree(root=ROOT).remove()",
            holes=("ROOT",),
            imports=(
                "from basstler.directory_tree import DirectoryTree",
                "import shutil",
            ),
        ),
    )
)
