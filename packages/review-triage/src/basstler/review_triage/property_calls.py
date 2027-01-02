"""
Judging a property read turned into a call of a method without arguments as mechanical,
once every method the call may reach reproduces the property it replaces.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from enum import Enum, StrEnum

from basstler.git.base_and_head import BaseAndHead
from basstler.class_property import classproperty
from basstler.review_triage.call_targets import (
    BaseCommitReach,
    CallTarget,
    ReachableDefinition,
)
from basstler.review_triage.callee_resolutions import CalleeResolution
from basstler.review_triage.comparison import ChangeKind, ReviewReason
from basstler.review_triage.definitions import (
    FunctionDefinition,
    PropertyDecorator,
    UnprovenDefinition,
)
from basstler.review_triage.renames import RenameMap
from basstler.review_triage.tree_matching import (
    Finding,
    NodeFields,
    ProofEvidence,
    TreeMatcher,
)

# %% what the change consists of


class PropertyCallChange(ChangeKind, Enum):
    """
    The kinds of change of property reads this judgment finds.
    """

    PROPERTIES_CALLED = "properties called as methods"
    """
    Reads of properties became calls of methods without arguments doing what they did.
    """


# %% why a difference needs review


class UnprovenReplacement(StrEnum):
    """
    Why a method call is not shown to do what the property read it replaces did.
    """

    NO_DEFINITION = "no definition of the property is found in the base commit"
    """
    The base commit defines nothing the read may reach.
    """

    UNREADABLE_DEFINITION = "a definition it may reach is not read"
    """
    A definition the read or the call may reach cannot be read.
    """

    NO_METHOD = "no method the call may run is found in the head commit"
    """
    The head commit defines nothing an instance may run for the call.
    """

    NOT_A_PROPERTY = "the attribute read was no plain property"
    """
    The read may reach something other than a read-only property.
    """

    DECORATED_METHOD = "the method called is decorated"
    """
    The call may reach a method whose decorators may change what calling it does.
    """

    NOT_REPRODUCED = "the method does not reproduce the property"
    """
    The call may reach a method whose code differs from that of the property it
    replaces.
    """

    RECEIVER_CLASS_UNKNOWN = (
        "the receiver's class is not inferred, and the methods of this name do not"
        " reproduce the properties"
    )
    """
    The receiver's class is unknown, and some method of the name differs from the
    property of its class.
    """


@dataclass(frozen=True, kw_only=True)
class UnprovenPropertyCall(ReviewReason):
    """
    A method call replacing a property read, not shown to do what the read did.
    """

    method_name: str
    """
    The name of the method called.
    """

    cause: UnprovenReplacement
    """
    Why it is not shown.
    """

    unproven_definitions: tuple[str, ...]
    """
    The qualified names of the definitions the read or the call may reach that are
    not reproduced on the other side or cannot be read.
    """

    @property
    def explanation(self) -> str:
        if not self.unproven_definitions:
            return f"`{self.method_name}()` - {self.cause}"
        listed = ", ".join(f"`{name}`" for name in self.unproven_definitions)
        return f"`{self.method_name}()` - {self.cause}: {listed}"


# %% findings


@dataclass(frozen=True, kw_only=True)
class MethodCode:
    """
    A method by its name and the code it runs.
    """

    qualified_name: str
    """
    Its name, after the name of the class defining it.
    """

    code: str
    """
    Its code, as :meth:`FunctionDefinition.undecorated_code` gives it.
    """


@dataclass(frozen=True, kw_only=True)
class PropertyCall(Finding):
    """
    A read of a property the head commit replaces by calling a method without
    arguments.
    """

    target: CallTarget
    """
    What the call reaches its method through, in the head commit's names.
    """

    method_name: str
    """
    The name of the method called.
    """

    line: int
    """
    The line of the head version the call starts on.
    """

    @classproperty
    def kind(cls) -> ChangeKind:
        return PropertyCallChange.PROPERTIES_CALLED

    def unproven_reason(
        self, *, evidence: ProofEvidence
    ) -> UnprovenPropertyCall | None:
        """
        ``None`` when the read reaches only plain properties, the call only undecorated
        methods an instance may run, and each property's code, renamed, is that of one
        such method, each method reproducing one property.
        """
        reach = evidence.base_reach_of(target=self.target)
        head_definitions = evidence.signatures.head.definitions
        methods = [
            found
            for found in self.target.reachable_definitions(
                reader=evidence.signatures.head
            )
            if not isinstance(found.definition, FunctionDefinition)
            or head_definitions.runs_on_instances(method=found.definition)
        ]
        unreadable = [
            found
            for found in (*reach.definitions, *methods)
            if isinstance(found.definition, UnprovenDefinition)
        ]
        if unreadable:
            return self.reason(
                cause=UnprovenReplacement.UNREADABLE_DEFINITION, unproven=unreadable
            )
        return (
            self.property_reason(reach=reach)
            or self.method_reason(methods=methods)
            or self.reproduction_reason(reach=reach, methods=methods, evidence=evidence)
        )

    def property_reason(self, *, reach: BaseCommitReach) -> UnprovenPropertyCall | None:
        """
        :param reach: What the read may reach in the base commit.
        :return: Why it may reach something else than plain properties, ``None`` when it
            cannot.
        """
        if not reach.definitions:
            return self.reason(cause=UnprovenReplacement.NO_DEFINITION, unproven=[])
        not_properties = [
            found
            for found in reach.definitions
            if not isinstance(found.definition, FunctionDefinition)
            or found.definition.decorators != (PropertyDecorator.PROPERTY,)
        ]
        if not_properties:
            return self.reason(
                cause=UnprovenReplacement.NOT_A_PROPERTY, unproven=not_properties
            )
        return None

    def method_reason(
        self, *, methods: list[ReachableDefinition]
    ) -> UnprovenPropertyCall | None:
        """
        :param methods: The methods the head commit's call may reach.
        :return: Why it may reach something else than undecorated methods, ``None`` when
            it cannot.
        """
        if not methods:
            return self.reason(cause=UnprovenReplacement.NO_METHOD, unproven=[])
        decorated = [
            found
            for found in methods
            if not isinstance(found.definition, FunctionDefinition)
            or found.definition.decorators
        ]
        if decorated:
            return self.reason(
                cause=UnprovenReplacement.DECORATED_METHOD, unproven=decorated
            )
        return None

    def reproduction_reason(
        self,
        *,
        reach: BaseCommitReach,
        methods: list[ReachableDefinition],
        evidence: ProofEvidence,
    ) -> UnprovenPropertyCall | None:
        """
        :param reach: What the read may reach in the base commit, all plain properties.
        :param methods: The undecorated methods the head commit's call may reach.
        :param evidence: What both commits define.
        :return: Why a method may do something else than the property it replaces,
            ``None`` when each reproduces one.
        """
        unreproduced = self.unreproduced(
            properties=reach.definitions, methods=methods, evidence=evidence
        )
        if not unreproduced:
            return None
        if reach.known_by_name_only:
            return self.reason(
                cause=UnprovenReplacement.RECEIVER_CLASS_UNKNOWN, unproven=unreproduced
            )
        return self.reason(
            cause=UnprovenReplacement.NOT_REPRODUCED, unproven=unreproduced
        )

    @staticmethod
    def unreproduced(
        *,
        properties: tuple[ReachableDefinition, ...],
        methods: list[ReachableDefinition],
        evidence: ProofEvidence,
    ) -> list[ReachableDefinition]:
        """
        :param properties: The properties the base commit's read may reach.
        :param methods: The methods the head commit's call may reach.
        :param evidence: What both commits define.
        :return: The properties no method reproduces under its renamed name, or, when
            there are none, the methods reproducing no property.
        """
        renames = evidence.renames
        property_by_code = {
            MethodCode(
                qualified_name=renames.renamed_identifier(
                    identifier=renamed.qualified_name
                ),
                code=renamed.undecorated_code(renames=renames),
            ): found
            for found in properties
            for renamed in (evidence.renamed_definition(definition=found.definition),)
        }
        method_by_code = {
            MethodCode(
                qualified_name=found.qualified_name,
                code=found.definition.undecorated_code(renames=RenameMap()),
            ): found
            for found in methods
        }
        return [
            found
            for code, found in property_by_code.items()
            if code not in method_by_code
        ] or [
            found
            for code, found in method_by_code.items()
            if code not in property_by_code
        ]

    def reason(
        self, *, cause: UnprovenReplacement, unproven: list[ReachableDefinition]
    ) -> UnprovenPropertyCall:
        """
        :param cause: Why the call is not shown to do what the read did.
        :param unproven: The definitions it may reach that are not shown to.
        :return: The reason for review naming them.
        """
        return UnprovenPropertyCall(
            line=self.line,
            method_name=self.method_name,
            cause=cause,
            unproven_definitions=tuple(
                sorted({found.qualified_name for found in unproven})
            ),
        )

    def looked_up_names(self, *, renames: RenameMap) -> frozenset[str]:
        return self.target.names_looked_up_in_base(renames=renames)


# %% rules


class PropertyReadAsMethodCall(NodeFields):
    """
    Allows reading an attribute to become calling the method of the same name without
    arguments on the same receiver.
    """

    @classmethod
    def applies(cls, *, value_type: type) -> bool:
        """
        To attributes only, unlike :meth:`NodeFields.applies`.
        """
        return issubclass(value_type, ast.Attribute)

    @classmethod
    def matches(cls, *, values: BaseAndHead[object], matcher: TreeMatcher) -> bool:
        """
        :meth:`NodeFields.matches`, also when a call of the method takes the place of a
        read.
        """
        if not isinstance(values.base, ast.Attribute) or not isinstance(
            values.head, ast.Call
        ):
            return super().matches(values=values, matcher=matcher)
        method = values.head.func
        if (
            not isinstance(method, ast.Attribute)
            or values.head.args
            or values.head.keywords
            or not isinstance(values.base.ctx, ast.Load)
            or values.base.attr != method.attr
            or not matcher.matches(
                values=BaseAndHead(base=values.base.value, head=method.value)
            )
        ):
            return False
        matcher.record(
            finding=PropertyCall(
                target=CalleeResolution.resolved_target(
                    function=values.base, scope=matcher.scope
                ),
                method_name=method.attr,
                line=values.head.lineno,
            )
        )
        return True
