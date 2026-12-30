"""
Finds directories removed with :func:`shutil.rmtree` instead of through
:class:`basstler.directory_tree.DirectoryTree`, and fixes the calls it can.
"""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import override

import libcst
from libcst import matchers

from basstler import directory_tree
from basstler.class_property import classproperty
from basstler.code_modification.patterns import CodePattern
from basstler.code_modification.positions import PositionedModule
from basstler.code_modification.references import ReferenceTo
from basstler.code_modification.specification import Specification
from basstler.code_modification.symbolic_expression import SymbolicExpression
from basstler.code_modification.syntax import CallSyntax
from basstler.code_rules.fixes import (
    BehaviourDeclaration,
    BehaviourEffect,
    CodeFix,
    FixableChecker,
    UnfixablePlace,
)
from basstler.directory_tree import DirectoryTree

# %% the patterns


class RemovalKeyword(StrEnum):
    """
    The keyword of :func:`shutil.rmtree` that :class:`DirectoryTree` has a field for.
    """

    IGNORE_ERRORS = "ignore_errors"
    """
    Whether errors during the removal are ignored.
    """


class DirectoryTreeKeyword(StrEnum):
    """
    The fields of :class:`DirectoryTree` the fix passes.
    """

    ROOT = "root"
    """
    Takes the path :func:`shutil.rmtree` was given.
    """

    IGNORE_NON_PERMISSION_ERRORS = "ignore_non_permission_errors"
    """
    Takes the value of :attr:`RemovalKeyword.IGNORE_ERRORS`.
    """


@dataclass(frozen=True, kw_only=True)
class TreeRemovalCall(CodePattern):
    """
    A call to :func:`shutil.rmtree`, whichever way the file imports it.

        >>> TreeRemovalCall.sources_in(source="import shutil as files; files.rmtree(clone)")
        ['files.rmtree(clone)']
        >>> TreeRemovalCall.sources_in(source="filesystem.rmtree(clone)")
        []
    """

    @classproperty
    def matcher(cls) -> matchers.Call:
        return matchers.Call(
            func=ReferenceTo(
                qualified_name=f"{shutil.__name__}.{shutil.rmtree.__name__}"
            ).matcher
        )


@dataclass(frozen=True, kw_only=True)
class ReplaceableTreeRemovalCall(CodePattern):
    """
    A call to :func:`shutil.rmtree` passing the directory by position and nothing else
    but ``ignore_errors``, which is all :class:`DirectoryTree` can take over.

        >>> pattern = ReplaceableTreeRemovalCall
        >>> pattern.sources_in(source="import shutil; shutil.rmtree(a, ignore_errors=True)")
        ['shutil.rmtree(a, ignore_errors=True)']
        >>> pattern.sources_in(source="import shutil; shutil.rmtree(a, onexc=handler)")
        []
        >>> pattern.sources_in(source="import shutil; shutil.rmtree(a, True)")
        ['shutil.rmtree(a, True)']
    """

    @classproperty
    def matcher(cls) -> matchers.Call:
        by_position = matchers.Arg(keyword=None, star="")
        ignored = matchers.Arg(keyword=matchers.Name(RemovalKeyword.IGNORE_ERRORS))
        return matchers.Call(
            func=TreeRemovalCall.matcher.func,
            args=[
                by_position,
                matchers.ZeroOrOne(matchers.OneOf(by_position, ignored)),
            ],
        )


# %% the fix


@dataclass(frozen=True, kw_only=True)
class DirectoryTreeFix(CodeFix[Specification]):
    """
    Removes the directory through :class:`DirectoryTree`, which keeps ignoring errors
    where the call ignored them.
    """

    @classproperty
    def behaviour(cls) -> BehaviourDeclaration:
        return BehaviourDeclaration(
            effect=BehaviourEffect.CHANGED,
            explanation="A read-only entry is made writable and removed instead of stopping the "
            "removal; errors the call ignored are still ignored, apart from a "
            "permission error that making the entry writable does not cure.",
        )

    def required_imports(self, *, specification: Specification) -> tuple[type, ...]:
        """
        :meth:`CodeFix.required_imports`: :class:`DirectoryTree`.
        """
        return (DirectoryTree,)

    def replacement(self, *, specification: Specification) -> libcst.BaseExpression:
        removal = libcst.ensure_type(specification.node, libcst.Call)
        path, *ignored = removal.args
        equal = CallSyntax.keyword_argument(
            keyword=DirectoryTreeKeyword.ROOT, value=path.value
        ).equal
        renamed = [
            argument.with_changes(
                keyword=libcst.Name(DirectoryTreeKeyword.IGNORE_NON_PERMISSION_ERRORS),
                equal=equal,
            )
            for argument in ignored
        ]
        tree = SymbolicExpression.naming(named=DirectoryTree).called_as_in(
            call=removal.with_changes(
                args=[
                    path.with_changes(
                        keyword=libcst.Name(DirectoryTreeKeyword.ROOT), equal=equal
                    ),
                    *renamed,
                ]
            )
        )
        return tree.remove().syntax_tree


# %% the check


@dataclass(frozen=True, kw_only=True)
class DirectoryTreeRemovalChecker(FixableChecker[Specification]):
    """
    Finds calls to :func:`shutil.rmtree` outside :mod:`basstler.directory_tree`; they
    stop at the read-only object files git leaves on Windows.
    """

    @classproperty
    @override
    def required_texts(cls) -> tuple[str, ...]:
        """
        :attr:`CodeRuleChecker.required_texts`: the function's name.
        """
        return (shutil.rmtree.__name__,)

    @classproperty
    def fix(cls) -> CodeFix[Specification]:
        return DirectoryTreeFix()

    @classproperty
    def violation_description(cls) -> str:
        return (
            f"removes a directory with {shutil.__name__}.{shutil.rmtree.__name__}, "
            "which stops at a read-only entry; call "
            f"{DirectoryTree.__name__}(...).{DirectoryTree.remove.__name__}()"
        )

    @override
    def checks(self, *, path: Path) -> bool:
        """
        Skips :mod:`basstler.directory_tree`; :meth:`FixableChecker.checks`.
        """
        return path.resolve() != Path(directory_tree.__file__).resolve()

    @override
    def specifications_of_module(
        self, *, module: PositionedModule
    ) -> Iterator[Specification]:
        for occurrence in ReplaceableTreeRemovalCall.found_in(module=module):
            yield Specification(location=occurrence.location, node=occurrence.node)

    @override
    def unfixable_places(self, *, module: PositionedModule) -> Iterator[UnfixablePlace]:
        """
        :meth:`FixableChecker.unfixable_places`: removals the fix cannot rewrite.
        """
        for occurrence in TreeRemovalCall.found_in(module=module):
            if not ReplaceableTreeRemovalCall.matches(
                node=occurrence.node, metadata=module.metadata
            ):
                yield UnfixablePlace(
                    location=occurrence.location,
                    reason="the fix takes over only a directory passed by position and "
                    f"{RemovalKeyword.IGNORE_ERRORS} after it",
                )
