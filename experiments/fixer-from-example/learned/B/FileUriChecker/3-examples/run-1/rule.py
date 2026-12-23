"""
Corrects file URLs built by putting a path after ``file://``.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from enum import Enum

import libcst
from libcst import matchers
from libcst.metadata import Assignment, ParentNodeProvider, ScopeProvider

from basstler.code_learning.rules import MatcherRule, RefusedNode, RewrittenNode
from basstler.code_modification.positions import PositionedModule

METHODS_GIVING_ABSOLUTE_PATHS = {"resolve", "absolute"}
METHODS_GIVING_SIMILAR_PATHS = {
    "expanduser",
    "joinpath",
    "with_name",
    "with_stem",
    "with_suffix",
}
PROPERTY_DECORATOR = matchers.Decorator(
    decorator=matchers.Name("property")
    | matchers.Name("cached_property")
    | matchers.Attribute(attr=matchers.Name("cached_property"))
)


class Evidence(Enum):
    """
    What the code shows about the value of an expression.
    """

    PATH = "a path, declared as one or known to be absolute"
    MAYBE_RELATIVE_PATH = "a path built in sight without being made absolute"
    UNKNOWN = "not known to be a path"


def weakest(evidence: Iterable[Evidence]) -> Evidence:
    """
    The evidence that holds whichever of several bindings is in effect.
    """
    found = set(evidence)
    for weak in (Evidence.UNKNOWN, Evidence.MAYBE_RELATIVE_PATH):
        if weak in found:
            return weak
    return Evidence.PATH


class PathFinder:
    """
    Tells which expressions of a module are ``pathlib.Path`` objects.
    """

    def __init__(self, module: PositionedModule) -> None:
        self.parents = module.metadata.resolve(ParentNodeProvider)
        self.scopes = module.metadata.resolve(ScopeProvider)

    def evidence_for(
        self,
        node: libcst.BaseExpression,
        seen: frozenset[libcst.CSTNode] = frozenset(),
    ) -> Evidence:
        """
        The evidence for an expression; bindings in `seen` are being examined already.
        """
        if isinstance(node, libcst.Name):
            return self._of_bindings(self._bindings_of_name(node), seen)
        if isinstance(node, libcst.Attribute):
            if matchers.matches(node.value, matchers.Name("self")):
                return self._of_bindings(self._bindings_of_field(node), seen)
            if node.attr.value == "parent":
                return self.evidence_for(node.value, seen)
        if isinstance(node, libcst.BinaryOperation) and isinstance(
            node.operator, libcst.Divide
        ):
            return self.evidence_for(node.left, seen)
        if isinstance(node, libcst.Call):
            return self._of_call(node, seen)
        return Evidence.UNKNOWN

    def _of_call(
        self, call: libcst.Call, seen: frozenset[libcst.CSTNode]
    ) -> Evidence:
        if self._is_named(call.func, "pathlib.Path"):
            return self._of_construction(call, seen)
        if self._is_named(call.func, "pathlib.Path.cwd") or self._is_named(
            call.func, "pathlib.Path.home"
        ):
            return Evidence.PATH
        if not isinstance(call.func, libcst.Attribute):
            return Evidence.UNKNOWN
        method = call.func.attr.value
        if method not in METHODS_GIVING_ABSOLUTE_PATHS | METHODS_GIVING_SIMILAR_PATHS:
            return Evidence.UNKNOWN
        receiver = self.evidence_for(call.func.value, seen)
        if receiver is Evidence.UNKNOWN or method in METHODS_GIVING_SIMILAR_PATHS:
            return receiver
        return Evidence.PATH

    def _of_construction(
        self, call: libcst.Call, seen: frozenset[libcst.CSTNode]
    ) -> Evidence:
        if not call.args or call.args[0].star:
            return Evidence.MAYBE_RELATIVE_PATH
        start = call.args[0].value
        if matchers.matches(start, matchers.Name("__file__")):
            return Evidence.PATH
        if isinstance(start, libcst.SimpleString):
            value = start.evaluated_value
            if isinstance(value, str) and value.startswith("/"):
                return Evidence.PATH
            return Evidence.MAYBE_RELATIVE_PATH
        if self.evidence_for(start, seen) is Evidence.PATH:
            return Evidence.PATH
        return Evidence.MAYBE_RELATIVE_PATH

    def _of_bindings(
        self, bindings: list[libcst.CSTNode], seen: frozenset[libcst.CSTNode]
    ) -> Evidence:
        if not bindings:
            return Evidence.UNKNOWN
        # A binding that refers to itself, `path = path / "x"`, is decided by the others.
        unseen = [binding for binding in bindings if binding not in seen]
        return weakest(
            [self._of_binding(binding, seen.union(bindings)) for binding in unseen]
        )

    def _of_binding(
        self, binding: libcst.CSTNode, seen: frozenset[libcst.CSTNode]
    ) -> Evidence:
        if isinstance(binding, libcst.Assign):
            return self.evidence_for(binding.value, seen)
        if isinstance(binding, libcst.Param) and binding.star not in ("*", "**"):
            return self._of_annotation(binding.annotation)
        if isinstance(binding, libcst.AnnAssign):
            declared = self._of_annotation(binding.annotation)
            if declared is Evidence.PATH and binding.value is not None:
                if (
                    self.evidence_for(binding.value, seen)
                    is Evidence.MAYBE_RELATIVE_PATH
                ):
                    return Evidence.MAYBE_RELATIVE_PATH
            return declared
        if isinstance(binding, libcst.FunctionDef) and any(
            matchers.matches(decorator, PROPERTY_DECORATOR)
            for decorator in binding.decorators
        ):
            return self._of_annotation(binding.returns)
        return Evidence.UNKNOWN

    def _of_annotation(self, annotation: libcst.Annotation | None) -> Evidence:
        if annotation is not None and self._is_named(
            annotation.annotation, "pathlib.Path"
        ):
            return Evidence.PATH
        return Evidence.UNKNOWN

    def _bindings_of_name(self, name: libcst.Name) -> list[libcst.CSTNode]:
        scope = self.scopes.get(name)
        if scope is None:
            return []
        return [
            self._statement_binding(assignment.node)
            if isinstance(assignment, Assignment)
            else name
            for assignment in scope[name.value]
        ]

    def _bindings_of_field(self, field: libcst.Attribute) -> list[libcst.CSTNode]:
        owner = self._enclosing_class(field)
        if owner is None:
            return []
        name = matchers.Name(field.attr.value)
        on_self = matchers.Attribute(value=matchers.Name("self"), attr=name)
        in_body = (
            matchers.AnnAssign(target=name)
            | matchers.Assign(
                targets=[
                    matchers.ZeroOrMore(),
                    matchers.AssignTarget(target=name),
                    matchers.ZeroOrMore(),
                ]
            )
            | matchers.FunctionDef(name=name)
        )
        members: list[libcst.CSTNode] = []
        for statement in owner.body.body:
            if isinstance(statement, libcst.SimpleStatementLine):
                members.extend(statement.body)
            else:
                members.append(statement)
        bindings = [member for member in members if matchers.matches(member, in_body)]
        for stored in matchers.findall(
            owner,
            matchers.AnnAssign(target=on_self) | matchers.AssignTarget(target=on_self),
        ):
            if self._enclosing_class(stored) is owner:
                bindings.append(self._statement_binding(stored))
        return bindings

    def _statement_binding(self, node: libcst.CSTNode) -> libcst.CSTNode:
        """
        The assignment or parameter that a bound name or target belongs to.
        """
        while isinstance(node, (libcst.Name, libcst.AssignTarget)):
            node = self.parents[node]
        return node

    def _enclosing_class(self, node: libcst.CSTNode) -> libcst.ClassDef | None:
        while not isinstance(node, libcst.Module):
            node = self.parents[node]
            if isinstance(node, libcst.ClassDef):
                return node
        return None

    def _is_named(self, node: libcst.CSTNode, qualified_name: str) -> bool:
        scope = self.scopes.get(node)
        if scope is None:
            return False
        names = {found.name for found in scope.get_qualified_names_for(node)}
        return names == {qualified_name}


class FileUrlFromPath(MatcherRule):
    """
    Replaces ``f"file://{path}"`` by ``path.as_uri()``, which also escapes the path.
    """

    def matches_in(
        self, *, module: PositionedModule
    ) -> Iterator[RewrittenNode | RefusedNode]:
        finder = PathFinder(module)
        for url in matchers.findall(module.module, matchers.FormattedString()):
            if not matchers.matches(
                url,
                matchers.FormattedString(
                    parts=[
                        matchers.FormattedStringText("file://"),
                        matchers.FormattedStringExpression(),
                        matchers.ZeroOrMore(),
                    ]
                ),
            ):
                continue
            inserted = url.parts[1]
            if len(url.parts) > 2 or isinstance(
                finder.parents[url], libcst.ConcatenatedString
            ):
                yield RefusedNode(node=url, reason="more text follows the path")
                continue
            if inserted.conversion or inserted.format_spec or inserted.equal:
                yield RefusedNode(node=url, reason="the path is specially formatted")
                continue
            path = inserted.expression
            evidence = finder.evidence_for(path)
            if evidence is not Evidence.PATH:
                yield RefusedNode(node=url, reason=f"the value is {evidence.value}")
                continue
            if isinstance(path, libcst.BinaryOperation) and not path.lpar:
                path = path.with_changes(
                    lpar=[libcst.LeftParen()], rpar=[libcst.RightParen()]
                )
            yield RewrittenNode(
                node=url,
                replacement=libcst.Call(
                    func=libcst.Attribute(value=path, attr=libcst.Name("as_uri")),
                    lpar=url.lpar,
                    rpar=url.rpar,
                ),
                imports=(),
                kind="file URL from a path",
            )


RULE = FileUrlFromPath()
