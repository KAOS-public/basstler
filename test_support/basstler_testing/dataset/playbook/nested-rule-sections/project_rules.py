"""
A project's own rules, two levels of sections below a shared one.
"""

from __future__ import annotations

from basstler.class_property import classproperty
from basstler.code_rules.rule import Section
from basstler_testing.dataset.code_rules.shared_section import SharedRules


class OwnRules(Section):
    """
    Rules of the project.
    """

    @classproperty
    def parent(cls) -> type[Section]:
        return SharedRules

    OWN = "Follow the project's own rules."


class InnerRules(Section):
    """
    Rules on one topic of the project.
    """

    @classproperty
    def parent(cls) -> type[Section]:
        return OwnRules

    INNER = "Follow the rules of one topic."
