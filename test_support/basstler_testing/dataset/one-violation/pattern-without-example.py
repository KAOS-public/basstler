"""
Breaks one rule in one place, with no other text its check may look for.
"""

from __future__ import annotations

from basstler.code_modification.patterns import CodePattern


class AnyNode(CodePattern):
    """
    Any code.
    """
