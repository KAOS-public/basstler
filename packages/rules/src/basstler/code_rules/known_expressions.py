"""
The expressions of a module whose value its own code shows to be of one kind, also where
a name stands for them.
"""

from __future__ import annotations

import pathlib
from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

import libcst
from libcst import matchers
from libcst.helpers import get_full_name_for_node
from libcst.metadata import Assignment, BaseAssignment, ClassScope, ScopeProvider

from basstler.class_property import classproperty
from basstler.code_modification.patterns import CodePattern
from basstler.code_modification.positions import PositionedModule
from basstler.code_modification.references import ReferenceTo
from basstler.code_rules.posix_path_text import PARENT_ATTRIBUTE, PATH_METHODS

# %% names bound out of sight


@dataclass(frozen=True, kw_only=True)
class NameTakenInPlace(CodePattern):
    """
    A name bound by a pattern of a ``match`` statement or by ``:=``, which is saved as
    :attr:`saved_name`.

        >>> source = "[page for _ in pages if (page := _)]"
        >>> NameTakenInPlace.sources_in(source=source)
        ['(page := _)']
    """

    @classproperty
    def saved_name(cls) -> str:
        """
        The name the bound name is saved under when the pattern matches.
        """
        return "name"

    @classproperty
    def matcher(cls) -> matchers.OneOf:
        name = matchers.SaveMatchedNode(matchers.Name(), cls.saved_name)
        return matchers.OneOf(
            matchers.MatchAs(name=name),
            matchers.MatchStar(name=name),
            matchers.MatchMapping(rest=name),
            matchers.NamedExpr(target=name),
        )


@dataclass(frozen=True, kw_only=True)
class UntracedBindings:
    """
    What a module binds in ways that a search for the assignments of a name misses.
    """

    module: PositionedModule
    """
    The module.
    """

    @cached_property
    def names(self) -> frozenset[str]:
        """
        Every name bound within a pattern or an expression.
        """
        return frozenset(
            NameTakenInPlace.captures(node=occurrence.node)[
                NameTakenInPlace.saved_name
            ].value
            for occurrence in NameTakenInPlace.found_in(module=self.module)
        )

    @cached_property
    def any_name(self) -> bool:
        """
        Whether the module imports every name of another, which may be any.
        """
        return any(
            isinstance(node, libcst.ImportStar) for node in self.module.positions
        )

    def may_bind(self, *, reference: libcst.BaseExpression) -> bool:
        """
        :param reference: A name, or an attribute of one, in :attr:`module`.
        :return: Whether the name may be bound out of sight.

        >>> def may_bind(source: str) -> bool:
        ...     module = PositionedModule(module=libcst.parse_module(source))
        ...     return UntracedBindings(module=module).may_bind(
        ...         reference=libcst.parse_expression("page.open")
        ...     )
        >>> may_bind("from pages import *"), may_bind("(page := 1)"), may_bind("page = 1")
        (True, True, False)
        """
        full_name = get_full_name_for_node(reference) or ""
        return self.any_name or full_name.partition(".")[0] in self.names


# %% expressions of one kind


@dataclass(frozen=True, kw_only=True)
class KnownExpressions(ABC):
    """
    The expressions of a module that certainly give one kind of value.
    """

    module: PositionedModule
    """
    The module.
    """

    @cached_property
    def untraced_bindings(self) -> UntracedBindings:
        """
        What :attr:`module` binds out of sight.
        """
        return UntracedBindings(module=self.module)

    @cached_property
    def values_by_target(
        self,
    ) -> Mapping[libcst.BaseAssignTargetExpression, libcst.BaseExpression]:
        """
        What each name, attribute or item is given, by the target that names it.
        """
        return {
            target.target: node.value
            for node in self.module.positions
            if isinstance(node, libcst.Assign)
            for target in node.targets
        }

    def include(
        self,
        *,
        expression: libcst.BaseExpression,
        followed: frozenset[BaseAssignment] = frozenset(),
    ) -> bool:
        """
        :param expression: An expression of :attr:`module`.
        :param followed: The assignments that led to the expression.
        :return: Whether it shows its kind itself, or is a name given nothing else; no
            name in the body of a class, which may stand for two things there.
        """
        if not isinstance(expression, libcst.Name):
            return self.shows_kind(expression=expression, followed=followed)
        scope = self.module.metadata.resolve(ScopeProvider)[expression]
        if isinstance(scope, ClassScope) or self.untraced_bindings.may_bind(
            reference=expression
        ):
            return False
        assignments = scope[expression.value]
        return bool(assignments) and all(
            assignment not in followed
            and isinstance(assignment, Assignment)
            and self.gives_kind(assignment=assignment, followed=followed | {assignment})
            for assignment in assignments
        )

    def gives_kind(
        self, *, assignment: Assignment, followed: frozenset[BaseAssignment]
    ) -> bool:
        """
        :param assignment: A place in :attr:`module` that gives a name its value.
        :param followed: The assignments that led to it, itself among them.
        :return: Whether that value is certainly of the kind.
        """
        value = self.values_by_target.get(assignment.node)
        return value is not None and self.include(expression=value, followed=followed)

    @abstractmethod
    def shows_kind(
        self, *, expression: libcst.BaseExpression, followed: frozenset[BaseAssignment]
    ) -> bool:
        """
        :param expression: An expression of :attr:`module` other than a name.
        :param followed: The assignments that led to it.
        :return: Whether what is written there certainly gives the kind.
        """


# %% paths

PATH_CLASS = f"{pathlib.__name__}.{Path.__name__}"
"""
The full name of the class of a path that reads and writes files.
"""


@dataclass(frozen=True, kw_only=True)
class NewPath(CodePattern):
    """
    A call that makes a :class:`pathlib.Path` of no other path.

        >>> source = "from pathlib import Path; Path('a'); Path.cwd(); Box('a')"
        >>> NewPath.sources_in(source=source)
        ["Path('a')", 'Path.cwd()']
    """

    @classproperty
    def matcher(cls) -> matchers.Call:
        return matchers.Call(
            func=matchers.OneOf(
                *(
                    ReferenceTo(qualified_name=name).sole_matcher
                    for name in (
                        PATH_CLASS,
                        f"{PATH_CLASS}.{Path.cwd.__name__}",
                        f"{PATH_CLASS}.{Path.home.__name__}",
                    )
                )
            )
        )


@dataclass(frozen=True, kw_only=True)
class PathOfPath(CodePattern):
    """
    An expression that gives a path where it starts from one, which is saved as
    :attr:`saved_start_name`.

        >>> PathOfPath.sources_in(source="page / 'a'; page.parent; page.resolve(); page.name")
        ["page / 'a'", 'page.parent', 'page.resolve()']
    """

    @classproperty
    def saved_start_name(cls) -> str:
        """
        The name the expression it starts from is saved under.
        """
        return "start"

    @classproperty
    def matcher(cls) -> matchers.OneOf:
        start = matchers.SaveMatchedNode(matchers.DoNotCare(), cls.saved_start_name)
        return matchers.OneOf(
            matchers.BinaryOperation(left=start, operator=matchers.Divide()),
            matchers.Attribute(value=start, attr=matchers.Name(PARENT_ATTRIBUTE)),
            matchers.Call(
                func=matchers.Attribute(
                    value=start,
                    attr=matchers.OneOf(*map(matchers.Name, sorted(PATH_METHODS))),
                )
            ),
        )


@dataclass(frozen=True, kw_only=True)
class PathAnnotation(CodePattern):
    """
    A parameter or variable said to be a :class:`pathlib.Path`.

        >>> source = "from pathlib import Path; size: int = 3; page: Path = found"
        >>> PathAnnotation.sources_in(source=source)
        ['page: Path = found']
    """

    @classproperty
    def matcher(cls) -> matchers.OneOf:
        annotation = matchers.Annotation(
            annotation=ReferenceTo(qualified_name=PATH_CLASS).sole_matcher
        )
        return matchers.OneOf(
            matchers.AnnAssign(annotation=annotation),
            matchers.Param(annotation=annotation),
        )


@dataclass(frozen=True, kw_only=True)
class KnownPaths(KnownExpressions):
    """
    The expressions of a module that certainly give a :class:`pathlib.Path`.
    """

    @cached_property
    def annotated(self) -> frozenset[libcst.CSTNode]:
        """
        Every parameter and every target of an assignment said to be a path.
        """
        return frozenset(
            occurrence.node.target
            if isinstance(occurrence.node, libcst.AnnAssign)
            else occurrence.node
            for occurrence in PathAnnotation.found_in(module=self.module)
        )

    def gives_kind(
        self, *, assignment: Assignment, followed: frozenset[BaseAssignment]
    ) -> bool:
        """
        :meth:`KnownExpressions.gives_kind`, or is said to be by its annotation.
        """
        return assignment.node in self.annotated or super().gives_kind(
            assignment=assignment, followed=followed
        )

    def shows_kind(
        self, *, expression: libcst.BaseExpression, followed: frozenset[BaseAssignment]
    ) -> bool:
        if NewPath.matches(node=expression, metadata=self.module.metadata):
            return not self.untraced_bindings.may_bind(reference=expression)
        step = PathOfPath.captures(node=expression)
        return step is not None and self.include(
            expression=step[PathOfPath.saved_start_name], followed=followed
        )
