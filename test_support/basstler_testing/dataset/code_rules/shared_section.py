"""
An installed section that a project nests its own sections under.
"""

from __future__ import annotations

from basstler.code_rules.rule import Section


class SharedRules(Section):
    """
    Rules a project adds to.
    """

    SHARE = "Share what every project needs."
