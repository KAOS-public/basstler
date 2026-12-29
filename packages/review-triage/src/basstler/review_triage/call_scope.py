"""
What the code around a call tells about the names it uses.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from basstler.review_triage.checked_expressions import CheckedExpressions
from basstler.review_triage.definitions import DefinitionIndex
from basstler.review_triage.name_scopes import ImportedDefinition, NameScope
from basstler.review_triage.python_source import PythonSource

# %% where a call is made


@dataclass(frozen=True, kw_only=True)
class CallScope:
    """
    What the code around a call tells about the names it uses.
    """

    enclosing_class: str | None = None
    """
    The name of the innermost class whose body holds the call.
    """

    parameter_types: dict[str, str] = field(default_factory=dict)
    """
    The class each parameter of the innermost enclosing function is annotated with, for
    the parameters the function never assigns to.
    """

    name_scopes: tuple[NameScope, ...] = ()
    """
    The scopes enclosing the call, the module's first and the innermost last.
    """

    imports: NameScope = field(default_factory=NameScope)
    """
    The names the imports of the file holding the call bind, wherever they are.
    """

    file_definitions: DefinitionIndex = field(default_factory=DefinitionIndex)
    """
    The definitions of the base version of the file holding the call.
    """

    module: PythonSource | None = None
    """
    The base version of the file holding the call, ``None`` when unknown.
    """

    checked_expressions: CheckedExpressions | None = None
    """
    The classes a type checker finds for the expressions of the changed files, ``None``
    without a type checker.
    """

    def defined_class_name(self, *, name: str) -> str:
        """
        :param name: A class name as the file spells it.
        :return: The name the class is defined under, which differs from *name* when
            the file imports it under another name.
        """
        bindings = self.imports.bindings.get(name, ())
        if len(bindings) == 1 and isinstance(bindings[0], ImportedDefinition):
            return bindings[0].defined_name
        return name
