"""
A rule that rewrites code: the places it changes, those it refuses, and its application
to a module.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

import libcst
from libcst.metadata import CodeRange

from basstler.code_learning.module_names import (
    ImportedName,
    ModuleNames,
    NamedImportsInsertion,
)
from basstler.code_learning.shapes import SyntaxShape
from basstler.code_modification.positions import PositionedModule
from basstler.code_modification.source_file import EditablePythonSourceFile
from basstler.code_modification.specification import Specification
from basstler.code_rules.fixes import UnfixablePlace

MOST_ROUNDS = 10
"""
How often a rule is applied to its own result before it is said never to end.
"""

# %% the module a rule is applied to


@dataclass(frozen=True, kw_only=True)
class RuleTarget:
    """
    A module a rule is applied to.
    """

    module: PositionedModule
    """
    The module and where its nodes lie.
    """

    path: Path
    """
    The file it was read from.
    """

    @classmethod
    def from_module(cls, *, module: libcst.Module, path: Path) -> RuleTarget:
        """
        :return: *module* as read from *path*.
        """
        return cls(module=PositionedModule(module=module), path=path)

    @classmethod
    def from_path(cls, *, path: Path) -> RuleTarget:
        """
        :param path: A Python file.
        :return: Its module.
        """
        return cls.from_module(
            module=EditablePythonSourceFile(path=path).parse(), path=path
        )

    @cached_property
    def names(self) -> ModuleNames:
        """
        What the module's names mean.
        """
        return ModuleNames(
            shape=SyntaxShape.from_node(node=self.module.module), path=self.path
        )

    def comments_in(self, *, node: libcst.CSTNode) -> list[str]:
        """
        :return: The comments written inside *node*.
        """
        found: list[str] = []
        waiting = [node]
        while waiting:
            current = waiting.pop()
            if isinstance(current, libcst.Comment):
                found.append(current.value)
            waiting.extend(current.children)
        return sorted(found)


# %% the places


@dataclass(frozen=True, kw_only=True)
class RulePlace(Specification):
    """
    One place a rule changes.
    """

    replacement: libcst.CSTNode
    """
    The code put in the place of :attr:`node`.
    """

    imports: tuple[ImportedName, ...] = ()
    """
    What the replacement needs imported.
    """

    kind: str = ""
    """
    What the place is like, in the words of the rule: places alike have the same.
    """

    def missing_imports(self, *, names: ModuleNames) -> tuple[ImportedName, ...]:
        """
        :param names: The names of the module the place is in.
        :return: Those of :attr:`imports` the module does not import yet.
        """
        return tuple(
            imported
            for imported in self.imports
            if imported.bound_name not in names.imported
        )

    def refusal(self, *, target: RuleTarget) -> str | None:
        """
        :param target: The module the place is in.
        :return: Why the change must not be made there without a person, ``None`` where
            nothing speaks against it.
        """
        if set(target.comments_in(node=self.node)) - set(
            target.comments_in(node=self.replacement)
        ):
            return "a comment in it would be lost"
        for imported in self.imports:
            if imported.is_provided_by(path=target.path):
                return f"the file is the one that defines {imported.bound_name}"
            if imported.is_relative:
                return f"{imported.bound_name} is imported relative to another module"
            known = target.names.imported.get(imported.bound_name)
            if imported.bound_name in target.names.assigned or (
                known is not None and known.qualified_name != imported.qualified_name
            ):
                return f"{imported.bound_name} means something else in this file"
        return None

    def applied_alone(self, *, target: RuleTarget) -> libcst.Module:
        """
        :param target: The module the place is in.
        :return: That module with only this place changed, and its imports added.
        """
        module = libcst.ensure_type(
            target.module.module.visit(PlaceRewriter(places=(self,))), libcst.Module
        )
        imports = NamedImportsInsertion(
            imported=self.missing_imports(names=target.names)
        )
        return imports.transform(module=module)


@dataclass(frozen=True, kw_only=True)
class Findings:
    """
    What a rule says of one module.
    """

    places: tuple[RulePlace, ...] = ()
    """
    The places it changes.
    """

    undecided: tuple[UnfixablePlace, ...] = ()
    """
    The places it refuses, each with the reason.
    """


# %% applying a rule


@dataclass(frozen=True, kw_only=True)
class RuleApplication:
    """
    A module after a rule was applied to it until it found nothing more.
    """

    module: libcst.Module
    """
    The module.
    """

    undecided: tuple[UnfixablePlace, ...] = ()
    """
    The places left, by their lines in :attr:`module`.
    """

    is_finished: bool = True
    """
    Whether the rule found nothing more in the end.
    """


class PlaceRewriter(libcst.CSTTransformer):
    """
    Changes several places of one module in one pass over it.
    """

    def __init__(self, *, places: Sequence[RulePlace]) -> None:
        """
        :param places: The places, none inside another.
        """
        super().__init__()
        self.replacements = {id(place.node): place.replacement for place in places}
        """
        The code taking each node's place, by the node's identity.
        """

    def on_visit(self, node: libcst.CSTNode) -> bool:
        """
        :return: Whether to look for places inside *node*: not in one that is replaced.
        """
        return id(node) not in self.replacements

    def on_leave(
        self, original_node: libcst.CSTNode, updated_node: libcst.CSTNode
    ) -> libcst.CSTNode:
        """
        :return: The code taking the node's place, or the node.
        """
        return self.replacements.get(id(original_node), updated_node)


class LearnedRule(ABC):
    """
    A rewrite learned from examples.
    """

    @abstractmethod
    def candidates(self, *, target: RuleTarget) -> Iterator[RulePlace | UnfixablePlace]:
        """
        :param target: A module.
        :return: Each place the rule would change, and each it cannot decide.
        """

    def may_apply(self, *, source: str) -> bool:
        """
        :param source: The text of a module.
        :return: Whether the module can hold a place at all, which spares parsing most.
        """
        return True

    def findings(self, *, target: RuleTarget) -> Findings:
        """
        :param target: A module.
        :return: The places the rule changes, and those it leaves to a person.
        """
        places: list[RulePlace] = []
        undecided: list[UnfixablePlace] = []
        for candidate in self.candidates(target=target):
            if isinstance(candidate, UnfixablePlace):
                undecided.append(candidate)
                continue
            reason = candidate.refusal(target=target)
            if reason is None:
                places.append(candidate)
                continue
            undecided.append(UnfixablePlace(location=candidate.location, reason=reason))
        return Findings(places=tuple(places), undecided=tuple(undecided))

    def applied(self, *, target: RuleTarget) -> RuleApplication:
        """
        :param target: A module, which is left as it is.
        :return: The module with every place the rule can decide changed.
        """
        for _ in range(MOST_ROUNDS):
            findings = self.findings(target=target)
            if not findings.places:
                return RuleApplication(
                    module=target.module.module, undecided=findings.undecided
                )
            chosen = self.outermost(places=findings.places)
            module = libcst.ensure_type(
                target.module.module.visit(PlaceRewriter(places=chosen)), libcst.Module
            )
            imports = NamedImportsInsertion(
                imported=tuple(
                    dict.fromkeys(
                        imported
                        for place in chosen
                        for imported in place.missing_imports(names=target.names)
                    )
                )
            )
            module = imports.transform(module=module)
            target = RuleTarget.from_module(
                module=libcst.parse_module(module.code), path=target.path
            )
        return RuleApplication(module=target.module.module, is_finished=False)

    @staticmethod
    def outermost(*, places: tuple[RulePlace, ...]) -> list[RulePlace]:
        """
        :return: The places inside no other, in the order of the source.
        """
        chosen: list[RulePlace] = []
        for place in sorted(
            places,
            key=lambda place: (
                place.location.start.line,
                place.location.start.column,
                -place.location.end.line,
                -place.location.end.column,
            ),
        ):
            if not any(place.overlaps(other=other) for other in chosen):
                chosen.append(place)
        return chosen


# %% a rule written as a syntax tree matcher


class MatcherRule(LearnedRule, ABC):
    """
    A rule written with a libcst matcher and the code that takes a match's place.
    """

    @abstractmethod
    def matches_in(
        self, *, module: PositionedModule
    ) -> Iterator[RewrittenNode | RefusedNode]:
        """
        :param module: A module.
        :return: Each node to rewrite with its new code, and each node the rule is about
            but cannot decide.
        """

    def candidates(self, *, target: RuleTarget) -> Iterator[RulePlace | UnfixablePlace]:
        for match in self.matches_in(module=target.module):
            location: CodeRange = target.module.positions[match.node]
            if isinstance(match, RefusedNode):
                yield UnfixablePlace(location=location, reason=match.reason)
                continue
            yield RulePlace(
                location=location,
                node=match.node,
                replacement=match.replacement,
                imports=tuple(
                    ImportedName.from_statement(source=statement)
                    for statement in match.imports
                ),
                kind=match.kind,
            )


@dataclass(frozen=True, kw_only=True)
class RewrittenNode:
    """
    A node of a module and the code to put in its place.
    """

    node: libcst.CSTNode
    """
    The node, as the module holds it.
    """

    replacement: libcst.CSTNode
    """
    The code taking its place.
    """

    imports: tuple[str, ...] = ()
    """
    The import statements the new code needs, each binding one name.
    """

    kind: str = ""
    """
    A few words saying which case of the rule this is.
    """


@dataclass(frozen=True, kw_only=True)
class RefusedNode:
    """
    A node the rule is about but leaves to a person.
    """

    node: libcst.CSTNode
    """
    The node, as the module holds it.
    """

    reason: str
    """
    Why the rule cannot decide it, as one clause.
    """
