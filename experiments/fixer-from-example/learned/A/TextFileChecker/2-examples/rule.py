"""
A rule learned from 5 correction(s).
"""

from __future__ import annotations

from basstler.code_learning.rewrites import Rewrite, RewriteRule

RULE = RewriteRule(
    rewrites=(
        Rewrite(
            before='PATH.write_text(TEXT, encoding="utf-8")',
            after="TextFile(path=PATH).write(text=TEXT)",
            holes=("PATH", "TEXT"),
            imports=("from basstler.text_file import TextFile",),
        ),
        Rewrite(
            before='PATH.read_text(encoding="utf-8")',
            after="TextFile(path=PATH).read()",
            holes=("PATH",),
            imports=("from basstler.text_file import TextFile",),
        ),
        Rewrite(
            before="PATH.write_text(TEXT)",
            after="TextFile(path=PATH).write(text=TEXT)",
            holes=("PATH", "TEXT"),
            imports=("from basstler.text_file import TextFile",),
        ),
    )
)
