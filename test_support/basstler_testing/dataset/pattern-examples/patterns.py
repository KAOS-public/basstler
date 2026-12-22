"""
Two code patterns, one of which shows what it matches.
"""

from __future__ import annotations

from basstler.code_modification.patterns import CodePattern


class ShownPattern(CodePattern):
    """
    A name.

        >>> ShownPattern.sources_in(source="name")
        ['name']
    """


class UnshownPattern(CodePattern):  # violation
    """
    A name, without an example.
    """


class NoPattern:
    """
    A class that is no pattern.
    """
