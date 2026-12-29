"""
Finds functions and methods whose name begins with a preposition.

Moved from krrood's development tools :cite:`krrood`.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import override

from basstler.code_rules.checker import CodeRuleChecker, CodeRuleViolation
from basstler.code_rules.imported_module import ImportedModule, InstalledCode
from basstler.code_rules.positional_parameters import SourceClasses

# %% the prepositions


class LeadingPreposition(StrEnum):
    """
    The prepositions that start a phrase only the class name in front of a method
    finishes.
    """

    AS = "as"
    """
    As in ``Pipe.as_hose``.
    """

    FOR = "for"
    """
    As in ``Pipe.for_hot_water``.
    """

    WITH = "with"
    """
    As in ``Pipe.with_insulation``.
    """

    OF = "of"
    """
    As in ``Pipe.of_steel``.
    """


# %% the check


@dataclass(frozen=True, kw_only=True)
class LeadingPrepositionChecker(CodeRuleChecker):
    """
    Finds every function and method whose first word, leading underscores aside, is one
    of the :class:`LeadingPreposition` members, apart from overrides of a method an
    installed base class named.
    """

    installed_code: InstalledCode = field(default_factory=InstalledCode)
    """
    The code whose names an override has to keep.
    """

    @override
    def violations(self, *, path: Path) -> Iterator[CodeRuleViolation]:
        imported = ImportedModule(path=path)
        for function in SourceClasses(path=path).functions():
            node = function.node
            first_word = node.name.lstrip("_").split("_")[0]
            if first_word not in list(LeadingPreposition):
                continue
            cls = imported.class_named(scope=function.class_scope)
            if cls is not None and self.installed_code.defines_inherited_method(
                cls=cls, method_name=node.name
            ):
                continue
            yield CodeRuleViolation(
                path=path,
                first_line=node.lineno,
                last_line=node.end_lineno,
                description=f"`{node.name}` begins with the preposition "
                f"`{first_word}`; name what it does as a verb phrase",
            )
