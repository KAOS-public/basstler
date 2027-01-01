"""
Rules as the base of a change holds them.
"""

from __future__ import annotations

from typing import override

from basstler.class_property import classproperty
from basstler.code_rules.prose_length import ProseLengthChecker
from basstler.code_rules.rule import CodeReference, Section


class DesignRules(Section):
    """
    A section of its own.
    """

    KEEP_IT_SIMPLE = "Keep designs simple"

    KEEP_IT_SMALL = ("Keep designs small", ("One class", "One subject"))


class DocumentationRules(Section):
    """
    A section nested under another.
    """

    @classproperty
    @override
    def parent(cls) -> type[Section]:
        """
        :attr:`Section.parent`: :class:`DesignRules`.
        """
        return DesignRules

    SHORT = ("Keep docstrings short", (), ProseLengthChecker())

    REFERENCE = f"Name classes as {CodeReference(target=Section).path} is named"


class ScopeRules(Section):
    """
    A section the change adds.
    """

    @classproperty
    @override
    def parent(cls) -> type[Section]:
        """
        :attr:`Section.parent`: :class:`DocumentationRules`.
        """
        return DocumentationRules

    ONE_SUBJECT = "A change has one subject"
