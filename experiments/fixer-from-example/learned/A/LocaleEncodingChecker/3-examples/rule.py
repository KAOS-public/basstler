"""
A rule learned from 7 correction(s).
"""

from __future__ import annotations

from basstler.code_learning.rewrites import Rewrite, RewriteRule

RULE = RewriteRule(
    rewrites=(
        Rewrite(
            before="subprocess.run(VALUE, text=True, **OTHERS)",
            after='subprocess.run(VALUE, encoding="utf-8", **OTHERS)',
            holes=("VALUE", "OTHERS"),
            imports=("import subprocess",),
        ),
        Rewrite(
            before="SOURCE.read_text(**OTHERS)",
            after='SOURCE.read_text(encoding="utf-8", **OTHERS)',
            holes=("SOURCE", "OTHERS"),
            imports=(),
        ),
        Rewrite(
            before="VALUE.write_text(VALUE_2, **OTHERS)",
            after='VALUE.write_text(VALUE_2, encoding="utf-8", **OTHERS)',
            holes=("VALUE", "VALUE_2", "OTHERS"),
            imports=(),
        ),
        Rewrite(
            before="open(PAGE, **OTHERS)",
            after='open(PAGE, encoding="utf-8", **OTHERS)',
            holes=("PAGE", "OTHERS"),
            imports=(),
        ),
        Rewrite(
            before="PAGE.open(VALUE, **OTHERS)",
            after='PAGE.open(VALUE, encoding="utf-8", **OTHERS)',
            holes=("PAGE", "VALUE", "OTHERS"),
            imports=(),
        ),
    )
)
