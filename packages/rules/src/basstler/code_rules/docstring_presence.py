"""
Finds modules, classes, functions and fields that have no docstring.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import override

import libcst

from basstler.code_modification.positions import PositionedModule
from basstler.code_modification.syntax import BodySyntax
from basstler.code_rules.checker import CodeRuleViolation
from basstler.code_rules.imported_module import ImportedModule, QualifiedNamePart
from basstler.code_rules.syntax_tree_checker import SyntaxTreeChecker

# %% what is documented


class DocumentedKind(StrEnum):
    """
    The kinds of code that carry a docstring.
    """

    MODULE = "module"
    """
    A whole source file.
    """

    CLASS = "class"
    """
    A class definition.
    """

    FUNCTION = "function"
    """
    A function or method definition.
    """

    FIELD = "field"
    """
    An annotated assignment in a class body.
    """


# %% the check


@dataclass(frozen=True, kw_only=True)
class MissingDocstringChecker(SyntaxTreeChecker):
    """
    Finds undocumented code; a method implementing an abstract method inherits its
    base's docstring and needs none of its own.
    """

    @override
    def violations_of_module(
        self, *, path: Path, module: PositionedModule
    ) -> Iterator[CodeRuleViolation]:
        if module.module.body and module.module.get_docstring(clean=False) is None:
            last_line = module.positions[module.module.body[-1]].end.line
            yield self.violation(
                path=path, kind=DocumentedKind.MODULE, first_line=1, last_line=last_line
            )
        yield from self.undocumented_definitions(
            path=path,
            module=module,
            parent=module.module,
            scope=(),
            imported=ImportedModule(path=path),
        )

    def undocumented_definitions(
        self,
        *,
        path: Path,
        module: PositionedModule,
        parent: libcst.CSTNode,
        scope: tuple[str, ...],
        imported: ImportedModule,
        methods: frozenset[libcst.CSTNode] = frozenset(),
    ) -> Iterator[CodeRuleViolation]:
        """
        :param module: The module of *path*.
        :param parent: A node whose descendants are checked.
        :param scope: The parts of the qualified name of what encloses *parent*; empty
            at module level.
        :param imported: The module of *path* as Python imports it.
        :param methods: The functions defined directly in the body of the class
            enclosing *parent*.
        :return: A violation for every undocumented class, function and field below
            *parent*. A method is skipped when its class cannot be looked up, and
            when it implements an abstract method, whose docstring suffices.
        """
        for node in parent.children:
            if isinstance(node, libcst.ClassDef):
                yield from self.undocumented_fields(
                    path=path, module=module, definition=node
                )
                if node.get_docstring(clean=False) is None:
                    yield self.definition_violation(
                        path=path,
                        module=module,
                        kind=DocumentedKind.CLASS,
                        definition=node,
                    )
                class_scope = (*scope, node.name.value)
                members = frozenset(
                    statement
                    for statement in BodySyntax(body=node.body).statements
                    if isinstance(statement, libcst.FunctionDef)
                )
                yield from self.undocumented_definitions(
                    path=path,
                    module=module,
                    parent=node,
                    scope=class_scope,
                    imported=imported,
                    methods=members,
                )
                continue
            if not isinstance(node, libcst.FunctionDef):
                yield from self.undocumented_definitions(
                    path=path,
                    module=module,
                    parent=node,
                    scope=scope,
                    imported=imported,
                    methods=methods,
                )
                continue
            if node.get_docstring(clean=False) is None and not self.is_exempt_method(
                methods=methods, scope=scope, node=node, imported=imported
            ):
                yield self.definition_violation(
                    path=path,
                    module=module,
                    kind=DocumentedKind.FUNCTION,
                    definition=node,
                )
            yield from self.undocumented_definitions(
                path=path,
                module=module,
                parent=node,
                scope=(*scope, node.name.value, QualifiedNamePart.LOCALS),
                imported=imported,
            )

    @staticmethod
    def is_exempt_method(
        *,
        methods: frozenset[libcst.CSTNode],
        scope: tuple[str, ...],
        node: libcst.FunctionDef,
        imported: ImportedModule,
    ) -> bool:
        """
        :return: Whether *node* is a method that needs no docstring of its own: its class
            cannot be looked up, or it implements an abstract method.
        """
        if node not in methods:
            return False
        if imported.class_named(scope=scope) is None:
            return True
        return imported.implements_abstract_method(
            scope=scope, method_name=node.name.value
        )

    def undocumented_fields(
        self, *, path: Path, module: PositionedModule, definition: libcst.ClassDef
    ) -> Iterator[CodeRuleViolation]:
        """
        :return: A violation for every annotated assignment in *definition*'s body that no
            string literal directly follows.
        """
        statements = BodySyntax(body=definition.body).statements
        for index, statement in enumerate(statements):
            if not isinstance(statement, libcst.AnnAssign):
                continue
            following = statements[index + 1 : index + 2]
            if following and BodySyntax.is_string(statement=following[0]):
                continue
            location = module.positions[statement]
            yield self.violation(
                path=path,
                kind=DocumentedKind.FIELD,
                first_line=location.start.line,
                last_line=location.end.line,
            )

    def definition_violation(
        self,
        *,
        path: Path,
        module: PositionedModule,
        kind: DocumentedKind,
        definition: libcst.ClassDef | libcst.FunctionDef,
    ) -> CodeRuleViolation:
        """
        :return: The violation of the undocumented class or function *definition*,
            starting at its first decorator, else at its keyword.
        """
        decorators = definition.decorators
        first = module.positions[decorators[0] if decorators else definition]
        return self.violation(
            path=path,
            kind=kind,
            first_line=first.start.line,
            last_line=module.positions[definition].end.line,
        )

    @staticmethod
    def violation(
        *, path: Path, kind: DocumentedKind, first_line: int, last_line: int
    ) -> CodeRuleViolation:
        """
        :return: The violation of the undocumented *kind* of code spanning *first_line* to
            *last_line* of *path*.
        """
        return CodeRuleViolation(
            path=path,
            first_line=first_line,
            last_line=last_line,
            description=f"{kind} has no docstring; add one",
        )
