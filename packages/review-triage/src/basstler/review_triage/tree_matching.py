"""
Comparing two syntax trees node by node, where pluggable rules allow particular
differences and record each as a finding that is proved harmless afterwards.
"""

from __future__ import annotations

import ast
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from krrood.patterns.interface import Interface
from krrood.patterns.specificity_ranking import SpecificityRule

from basstler.class_property import classproperty
from basstler.review_triage.call_scope import CallScope
from basstler.review_triage.call_targets import BaseCommitReach, CallTarget
from basstler.review_triage.comparison import ChangeKind, ReviewReason
from basstler.review_triage.checked_expressions import CheckedExpressions
from basstler.review_triage.definitions import DefinitionIndex, FunctionDefinition
from basstler.review_triage.member_renames import MemberRenamer
from basstler.review_triage.name_scopes import NameScope
from basstler.review_triage.python_source import NameBindings, PythonSource
from basstler.review_triage.renames import RenameMap
from basstler.review_triage.signatures import SignatureReader

# %% what a finding is proved against


@dataclass(frozen=True, kw_only=True)
class ProofEvidence:
    """
    The definitions of both commits a pull request compares, and its renames.
    """

    base_signatures: SignatureReader
    """
    Reads the base commit's signatures.
    """

    head_signatures: SignatureReader
    """
    Reads the head commit's signatures.
    """

    renames: RenameMap
    """
    The renames the pull request makes throughout.
    """

    member_renamer: MemberRenamer | None = None
    """
    Renames the occurrences in the base commit proven to refer to a renamed member;
    ``None`` when the pull request renames none.
    """

    def base_reach_of(self, *, target: CallTarget) -> BaseCommitReach:
        """
        :param target: What a call reaches its callee through, in the head commit's
            names.
        :return: What it may reach in the base commit.
        """
        return BaseCommitReach.from_target(
            target=target, reader=self.base_signatures, renames=self.renames
        )

    def renamed_definition(
        self, *, definition: FunctionDefinition
    ) -> FunctionDefinition:
        """
        :param definition: A function or method of the base commit.
        :return: :meth:`MemberRenamer.renamed_definition` of it, itself when the pull
            request renames no member.
        """
        if self.member_renamer is None:
            return definition
        return self.member_renamer.renamed_definition(
            definition=definition, definitions=self.base_signatures.definitions
        )


# %% findings


class Finding(Interface):
    """
    One allowed difference between the trees, harmless only once :meth:`unproven_reason`
    finds nothing.
    """

    @classproperty
    @abstractmethod
    def kind(cls) -> ChangeKind:
        """
        The kind of change a report lists this difference under.
        """

    @abstractmethod
    def unproven_reason(self, *, evidence: ProofEvidence) -> ReviewReason | None:
        """
        :param evidence: What both commits define.
        :return: Why the difference may change what the code does, ``None`` when it
            cannot.
        """

    @abstractmethod
    def looked_up_names(self, *, renames: RenameMap) -> frozenset[str]:
        """
        :param renames: The renames the pull request makes throughout.
        :return: The names whose definitions :meth:`unproven_reason` looks up, to find every
            finding's together in one search.
        """


# %% rules


class ValueComparison(SpecificityRule, ABC):
    """
    Compares a value of the base tree with the one at its place in the head tree; the
    most specific comparison applying to the base value's type compares it.
    """

    @classmethod
    @abstractmethod
    def applies(cls, *, value_type: type) -> bool:
        """
        :param value_type: The type of a value of the base tree.
        :return: Whether this comparison compares values of that type.
        """

    @classmethod
    @abstractmethod
    def matches(cls, *, base: object, head: object, matcher: TreeMatcher) -> bool:
        """
        :param base: A node of the base tree, a list of them or one of their values.
        :param head: What is at the same place in the head tree.
        :param matcher: The comparison in progress, for the values' parts and to record
            findings.
        :return: Whether the two are equal but for differences the rules allow.
        """


class EqualValues(ValueComparison):
    """
    Compares two values by equality.
    """

    @classmethod
    def applies(cls, *, value_type: type) -> bool:
        return True

    @classmethod
    def matches(cls, *, base: object, head: object, matcher: TreeMatcher) -> bool:
        return base == head


class ListItems(EqualValues):
    """
    Compares two lists item by item.
    """

    @classmethod
    def applies(cls, *, value_type: type) -> bool:
        """
        To lists only, unlike :meth:`EqualValues.applies`.
        """
        return issubclass(value_type, list)

    @classmethod
    def matches(cls, *, base: object, head: object, matcher: TreeMatcher) -> bool:
        """
        Item by item, unlike :meth:`EqualValues.matches`.
        """
        if not isinstance(base, list) or not isinstance(head, list):
            return False
        if not all(
            matcher.matches(base=base_item, head=head_item)
            for base_item, head_item in zip(base, head, strict=False)
        ):
            return False
        if len(base) < len(head):
            matcher.record_mismatch(head=head[len(base)])
        return len(base) == len(head)


class NodeFields(EqualValues):
    """
    Compares two nodes of one type field by field.
    """

    @classmethod
    def applies(cls, *, value_type: type) -> bool:
        """
        To nodes only, unlike :meth:`EqualValues.applies`.
        """
        return issubclass(value_type, ast.AST)

    @classmethod
    def matches(cls, *, base: object, head: object, matcher: TreeMatcher) -> bool:
        """
        Field by field when both nodes are of one type, unlike
        :meth:`EqualValues.matches`.
        """
        if not isinstance(base, ast.AST) or type(base) is not type(head):
            return False
        return cls.matches_node(base=base, head=head, matcher=matcher)

    @classmethod
    def matches_node(
        cls, *, base: ast.AST, head: ast.AST, matcher: TreeMatcher
    ) -> bool:
        """
        :param base: A node of the base tree.
        :param head: The node of the same type at the same place in the head tree.
        :param matcher: The comparison in progress, for the nodes' children and to
            record findings.
        :return: Whether the two are equal but for differences the rules allow.
        """
        return cls.matches_fields(base=base, head=head, matcher=matcher)

    @staticmethod
    def matches_fields(
        *,
        base: ast.AST,
        head: ast.AST,
        matcher: TreeMatcher,
        skipped: frozenset[str] = frozenset(),
    ) -> bool:
        """
        :param base: A node of the base tree.
        :param head: A node of the same type at the same place in the head tree.
        :param matcher: The comparison in progress.
        :param skipped: The fields the caller compares itself.
        :return: Whether every other field matches.
        """
        scoped = NameScope.code_fields(node=base)
        for (field_name, base_value), (_, head_value) in zip(
            ast.iter_fields(base), ast.iter_fields(head), strict=True
        ):
            if field_name in skipped:
                continue
            if field_name in scoped:
                matcher.name_scopes.append(NameScope.opened_by(node=base))
            matched = matcher.matches(base=base_value, head=head_value)
            if field_name in scoped:
                matcher.name_scopes.pop()
            if not matched:
                return False
        return True


class DifferenceRule(NodeFields, ABC):
    """
    Compares the nodes of some types, allowing a particular difference between them.
    """

    @classproperty
    @abstractmethod
    def node_types(cls) -> tuple[type[ast.AST], ...]:
        """
        The types of the nodes this rule compares.
        """

    @classmethod
    def applies(cls, *, value_type: type) -> bool:
        """
        To the nodes of :attr:`node_types` only, unlike :meth:`NodeFields.applies`.
        """
        return value_type in cls.node_types

    @classmethod
    @abstractmethod
    def matches_node(
        cls, *, base: ast.AST, head: ast.AST, matcher: TreeMatcher
    ) -> bool:
        """
        :param base: A node of the base tree of one of :attr:`node_types`.
        :param head: The node of the same type at the same place in the head tree.
        :param matcher: The comparison in progress, for the nodes' children and to
            record findings.
        :return: Whether the two are equal but for differences this rule allows.
        """


# %% the comparison


@dataclass(kw_only=True)
class TreeMatcher:
    """
    One comparison of a base tree with a head tree, and the findings it records.
    """

    head_imports: NameBindings
    """
    The names the head version's imports bind.
    """

    findings: list[Finding] = field(default_factory=list)
    """
    Every allowed difference found so far.
    """

    mismatched_lines: list[int] = field(default_factory=list)
    """
    The head lines where the trees were found not to match, innermost code first.
    """

    enclosing_classes: list[str] = field(default_factory=list)
    """
    The names of the classes whose bodies are being compared, innermost last.
    """

    parameter_types: list[dict[str, str]] = field(default_factory=list)
    """
    For each function whose body is being compared, innermost last, the class each
    parameter it never assigns to is annotated with.
    """

    name_scopes: list[NameScope] = field(default_factory=list)
    """
    The scopes whose code is being compared, the module's first and the innermost last.
    """

    imports: NameScope = field(default_factory=NameScope)
    """
    The names the imports of the base version bind, wherever they are.
    """

    file_definitions: DefinitionIndex = field(default_factory=DefinitionIndex)
    """
    The definitions of the base version of the file being compared.
    """

    module: PythonSource | None = None
    """
    The base version of the file being compared, ``None`` when unknown.
    """

    checked_expressions: CheckedExpressions | None = None
    """
    The classes a type checker finds for the expressions of the changed files, ``None``
    without a type checker.
    """

    comparison_by_type: dict[type, type[ValueComparison]] = field(default_factory=dict)
    """
    The comparison of each type of value met so far.
    """

    def comparison(self, *, value_type: type) -> type[ValueComparison]:
        """
        :param value_type: The type of a value of the base tree.
        :return: The comparison of values of that type.
        """
        if value_type not in self.comparison_by_type:
            self.comparison_by_type[value_type] = ValueComparison.most_applicable(
                value_type=value_type
            )
        return self.comparison_by_type[value_type]

    @property
    def scope(self) -> CallScope:
        """
        What the code around the nodes being compared tells about the names they use.
        """
        return CallScope(
            enclosing_class=(
                self.enclosing_classes[-1] if self.enclosing_classes else None
            ),
            parameter_types=self.parameter_types[-1] if self.parameter_types else {},
            name_scopes=tuple(self.name_scopes),
            imports=self.imports,
            file_definitions=self.file_definitions,
            module=self.module,
            checked_expressions=self.checked_expressions,
        )

    def matches(self, *, base: object, head: object) -> bool:
        """
        :param base: A node of the base tree, a list of them or one of their values.
        :param head: What is at the same place in the head tree.
        :return: Whether the two are equal but for differences the rules allow.
        """
        matched = self.comparison(value_type=type(base)).matches(
            base=base, head=head, matcher=self
        )
        if not matched:
            self.record_mismatch(head=head)
        return matched

    def attempt(self, *, base: object, head: object) -> bool:
        """
        :meth:`matches`, keeping the findings and mismatches it records only when the
        two match, so that a caller may try another way of matching them.
        """
        recorded = len(self.findings)
        mismatched = len(self.mismatched_lines)
        if self.matches(base=base, head=head):
            return True
        del self.findings[recorded:]
        del self.mismatched_lines[mismatched:]
        return False

    def record(self, *, finding: Finding) -> None:
        """
        :param finding: An allowed difference just found.
        """
        self.findings.append(finding)

    def record_mismatch(self, *, head: object) -> None:
        """
        :param head: What the head tree holds where the trees do not match; only a
            statement or an expression says a line.
        """
        if isinstance(head, (ast.stmt, ast.expr)):
            self.mismatched_lines.append(head.lineno)
