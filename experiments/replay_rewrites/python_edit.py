"""
Edits a rewrite makes to one module's syntax tree, keeping everything else as written.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import override

import libcst

# %% where an edit stands


@dataclass(kw_only=True, eq=False)
class ScopedEdit(libcst.CSTTransformer):
    """
    An edit that knows the classes and functions around the place it changes.
    """

    scopes: list[libcst.ClassDef | libcst.FunctionDef] = field(default_factory=list)
    """
    The definitions around the current place, outermost first.
    """

    def __post_init__(self) -> None:
        """
        Prepare the transformer this one extends.
        """
        super().__init__()

    def edited(self, *, source: str) -> str:
        """
        :param source: A module's source, which has to parse.
        :return: The source with the edit made wherever it applies.
        """
        return libcst.parse_module(source).visit(self).code

    @override
    def visit_ClassDef(self, node: libcst.ClassDef) -> None:
        """
        Enter a class.
        """
        self.scopes.append(node)

    @override
    def visit_FunctionDef(self, node: libcst.FunctionDef) -> None:
        """
        Enter a function.
        """
        self.scopes.append(node)

    @override
    def leave_ClassDef(
        self, original_node: libcst.ClassDef, updated_node: libcst.ClassDef
    ) -> libcst.ClassDef:
        """
        Leave a class.
        """
        self.scopes.pop()
        return updated_node

    @override
    def leave_FunctionDef(
        self, original_node: libcst.FunctionDef, updated_node: libcst.FunctionDef
    ) -> libcst.FunctionDef:
        """
        Leave a function.
        """
        self.scopes.pop()
        return updated_node

    @property
    def class_name(self) -> str:
        """
        The nearest class around the current place, empty outside any.
        """
        return next(
            (
                scope.name.value
                for scope in reversed(self.scopes)
                if isinstance(scope, libcst.ClassDef)
            ),
            "",
        )

    @property
    def is_directly_in_class(self) -> bool:
        """
        Whether the nearest definition around the current place is a class.
        """
        return bool(self.scopes) and isinstance(self.scopes[-1], libcst.ClassDef)

    def owner_name(self, *, receiver: libcst.BaseExpression) -> str:
        """
        :param receiver: What a method is looked up on.
        :return: The class it certainly is, or is an instance of; empty when that is not
            plain from the text.
        """
        name = receiver.func if isinstance(receiver, libcst.Call) else receiver
        if not isinstance(name, libcst.Name):
            return ""
        if name.value in {"self", "cls", "super"}:
            return self.class_name
        return name.value if name.value[:1].isupper() else ""
