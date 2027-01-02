"""
Judging a Python change that passes positional arguments by keyword, makes parameters
keyword-only or adds identity decorators as mechanical, once every call is shown to
bind the same values to the same parameters as before.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from enum import Enum, StrEnum

from basstler.git.base_and_head import BaseAndHead
from basstler.class_property import classproperty
from basstler.review_triage.call_targets import CallTarget, ReachableDefinition
from basstler.review_triage.callee_resolutions import CalleeResolution
from basstler.review_triage.call_scope import BaseFileContext
from basstler.review_triage.comparison import (
    ChangeKind,
    ChangeKinds,
    ChangedPart,
    JudgmentContext,
    MechanicalChange,
    PythonComparison,
    ReviewReason,
    UnprovenChange,
)
from basstler.review_triage.definitions import (
    DataclassName,
    DefinitionIndex,
    SourceDefinitions,
)
from basstler.review_triage.name_scopes import NameScope
from basstler.review_triage.python_source import NameBindings, PythonSource
from basstler.review_triage.renames import RenameMap
from basstler.review_triage.signatures import DecoratorPolicy, SignatureReader
from basstler.review_triage.tree_matching import (
    DifferenceRule,
    Finding,
    ProofEvidence,
    TreeMatcher,
)

# %% what the change consists of


class KeywordChange(ChangeKind, Enum):
    """
    The kinds of change of calls, parameters and decorators this judgment finds.
    """

    KEYWORD_ARGUMENTS = "keyword arguments"
    """
    Positional arguments are passed by the names of the parameters they were bound to.
    """

    KEYWORD_ONLY = "keyword-only parameters"
    """
    Parameters or dataclass fields became keyword-only; a call left passing them
    positionally fails instead of binding differently.
    """

    IDENTITY_DECORATORS = "identity decorators"
    """
    Decorators that return what they decorate unchanged were added.
    """


# %% why a difference needs review


class UnprovenBinding(StrEnum):
    """
    Why a call passing arguments by keyword is not shown to bind them as before.
    """

    RECEIVER_CLASS_UNKNOWN = (
        "the receiver's class is not inferred, and the methods of this name bind the"
        " arguments differently"
    )
    """
    The method is found by name only, and its definitions disagree.
    """

    SEVERAL_DEFINITIONS = "the definitions of this name bind the arguments differently"
    """
    The function is found by name only, and its definitions disagree.
    """

    BINDS_DIFFERENTLY = "the callee binds the arguments to other parameters"
    """
    Every definition taking the arguments binds them to other parameters than the
    keywords name.
    """

    INCOMPATIBLE_OVERRIDES = (
        "these overrides name the parameters otherwise than the rest of the class"
        " hierarchy, so they cannot stand in for it (a Liskov substitution violation)"
    )
    """
    The receiver's class is known, and some definitions in its hierarchy bind the
    arguments to the parameters the keywords name while others do not.
    """

    NO_DEFINITION = "no definition of the callee in the base commit takes the arguments"
    """
    The callee is defined outside the repository, or takes fewer arguments.
    """

    UNREADABLE_SIGNATURE = "a definition the call may reach has an unreadable signature"
    """
    A definition is decorated or built so its parameters cannot be read.
    """


@dataclass(frozen=True, kw_only=True)
class UnprovenKeywordCall(ReviewReason):
    """
    A call passing arguments by keyword, not shown to bind them as before.
    """

    callee: str
    """
    The name the call refers to its callee by.
    """

    cause: UnprovenBinding
    """
    Why it is not shown.
    """

    unproven_definitions: tuple[str, ...]
    """
    The qualified names of the definitions the call may reach that bind its arguments
    otherwise or have an unreadable signature.
    """

    @property
    def explanation(self) -> str:
        if not self.unproven_definitions:
            return f"`{self.callee}` - {self.cause}"
        listed = ", ".join(f"`{name}`" for name in self.unproven_definitions)
        return f"`{self.callee}` - {self.cause}: {listed}"


@dataclass(frozen=True, kw_only=True)
class UnprovenDecorator(ReviewReason):
    """
    An added decorator not shown to return what it decorates.
    """

    decorator: str
    """
    The name the decorator is referred to by.
    """

    @property
    def explanation(self) -> str:
        return f"`@{self.decorator}` is not shown to return what it decorates"


# %% findings


@dataclass(frozen=True, kw_only=True)
class KeywordConversion(Finding):
    """
    A call whose trailing positional arguments the head commit passes by keyword.
    """

    target: CallTarget
    """
    What the call reaches its callee through.
    """

    first_position: int
    """
    The position of the first argument now passed by keyword.
    """

    keywords: tuple[str, ...]
    """
    The keywords of the arguments from that position on, in order.
    """

    callee: str
    """
    The name the call refers to its callee by.
    """

    line: int
    """
    The line of the head version the call starts on.
    """

    calls_method: bool
    """
    Whether the callee is an attribute of a receiver.
    """

    @classproperty
    def kind(cls) -> ChangeKind:
        return KeywordChange.KEYWORD_ARGUMENTS

    def unproven_reason(self, *, evidence: ProofEvidence) -> UnprovenKeywordCall | None:
        """
        ``None`` when every definition the call may reach that takes its positional
        arguments binds each to the parameter of its keyword, and at least one takes
        them.
        """
        reach = evidence.base_reach_of(target=self.target)
        unreadable = [found for found in reach.definitions if found.signature is None]
        if unreadable:
            return self.reason(
                cause=UnprovenBinding.UNREADABLE_SIGNATURE, unproven=unreadable
            )
        keywords = tuple(
            evidence.renames.original_identifier(identifier=keyword)
            for keyword in self.keywords
        )
        taking = [
            found
            for found in reach.definitions
            if found.signature.accepts(
                argument_count=self.first_position + len(keywords)
            )
        ]
        if not taking:
            return self.reason(cause=UnprovenBinding.NO_DEFINITION, unproven=[])
        differing = [
            found
            for found in taking
            if not found.signature.binds(
                first_position=self.first_position, keywords=keywords
            )
        ]
        if not differing:
            return None
        if reach.known_by_name_only:
            cause = (
                UnprovenBinding.RECEIVER_CLASS_UNKNOWN
                if self.calls_method
                else UnprovenBinding.SEVERAL_DEFINITIONS
            )
        elif len(differing) < len(taking):
            cause = UnprovenBinding.INCOMPATIBLE_OVERRIDES
        else:
            cause = UnprovenBinding.BINDS_DIFFERENTLY
        return self.reason(cause=cause, unproven=differing)

    def reason(
        self, *, cause: UnprovenBinding, unproven: list[ReachableDefinition]
    ) -> UnprovenKeywordCall:
        """
        :param cause: Why the call is not shown to bind its arguments as before.
        :param unproven: The definitions it may reach that are not shown to.
        :return: The reason for review naming them.
        """
        return UnprovenKeywordCall(
            line=self.line,
            callee=self.callee,
            cause=cause,
            unproven_definitions=tuple(
                sorted({found.qualified_name for found in unproven})
            ),
        )

    def looked_up_names(self, *, renames: RenameMap) -> frozenset[str]:
        return self.target.names_looked_up_in_base(renames=renames)


@dataclass(frozen=True, kw_only=True)
class KeywordOnlyDefinition(Finding):
    """
    A definition whose trailing positional parameters, or whose dataclass fields,
    became keyword-only.
    """

    @classproperty
    def kind(cls) -> ChangeKind:
        return KeywordChange.KEYWORD_ONLY

    def unproven_reason(self, *, evidence: ProofEvidence) -> ReviewReason | None:
        """
        Always ``None``: a call still passing such a parameter positionally fails
        instead of binding it to another parameter.
        """
        return None

    def looked_up_names(self, *, renames: RenameMap) -> frozenset[str]:
        return frozenset()


@dataclass(frozen=True, kw_only=True)
class AddedDecorator(Finding):
    """
    A decorator, referred to by a plain name, added to a definition.
    """

    name: str
    """
    The name the decorator is referred to by.
    """

    line: int
    """
    The line of the head version the decorator is on.
    """

    @classproperty
    def kind(cls) -> ChangeKind:
        return KeywordChange.IDENTITY_DECORATORS

    def unproven_reason(self, *, evidence: ProofEvidence) -> UnprovenDecorator | None:
        """
        ``None`` when every definition of the decorator in the base commit returns what
        it decorates.
        """
        definitions = evidence.signatures.base.definitions
        defined_names = [
            name
            for name in evidence.renames.original_identifiers(identifier=self.name)
            if definitions.definitions_of(name=name)
        ]
        if defined_names and all(
            definitions.is_identity(name=name) for name in defined_names
        ):
            return None
        return UnprovenDecorator(line=self.line, decorator=self.name)

    def looked_up_names(self, *, renames: RenameMap) -> frozenset[str]:
        return renames.original_identifiers(identifier=self.name)


# %% callables that pass their arguments on


class PytestCallForwarder(StrEnum):
    """
    The functions of :mod:`pytest` that call the callable they are passed with all the
    arguments after it.
    """

    RAISES = "raises"
    """
    Expects the call to raise an exception.
    """

    WARNS = "warns"
    """
    Expects the call to issue a warning.
    """

    @classproperty
    def module(cls) -> str:
        """
        The module providing them.
        """
        return "pytest"

    @classproperty
    def callable_position(cls) -> int:
        """
        The position of the argument they call.
        """
        return 1

    @classmethod
    def forwards_arguments_of(cls, *, call: ast.Call, imports: NameBindings) -> bool:
        """
        :param call: A call.
        :param imports: The names its file imports.
        :return: Whether it calls one of these functions with a callable to call.
        """
        return len(call.args) > cls.callable_position and any(
            imports.refers_to(expression=call.func, module=cls.module, member=forwarder)
            for forwarder in cls
        )


# %% rules


class ArgumentsPassedByKeyword(DifferenceRule):
    """
    Allows a call to pass its trailing positional arguments by keyword, the argument
    expressions kept and evaluated in the same order; also to a callable that a
    :class:`PytestCallForwarder` passes them on to.
    """

    @classproperty
    def node_types(cls) -> tuple[type[ast.AST], ...]:
        return (ast.Call,)

    @classmethod
    def matches_node(
        cls, *, nodes: BaseAndHead[ast.Call], matcher: TreeMatcher
    ) -> bool:
        kept = len(nodes.head.args)
        moved = nodes.base.args[kept:]
        new_keywords = nodes.head.keywords[: len(moved)]
        if not (
            len(new_keywords) == len(moved)
            and matcher.matches(
                values=BaseAndHead(base=nodes.base.func, head=nodes.head.func)
            )
            and matcher.matches(
                values=BaseAndHead(base=nodes.base.args[:kept], head=nodes.head.args)
            )
            and matcher.matches(
                values=BaseAndHead(
                    base=nodes.base.keywords, head=nodes.head.keywords[len(moved) :]
                )
            )
        ):
            return False
        if not moved:
            return True
        callees, first_position = (
            BaseAndHead(base=nodes.base.func, head=nodes.head.func),
            kept,
        )
        if PytestCallForwarder.forwards_arguments_of(
            call=nodes.head, imports=matcher.head_imports
        ):
            callable_position = PytestCallForwarder.callable_position
            callees = nodes.apply_to_each(
                function=lambda call: call.args[callable_position]
            )
            first_position = kept - callable_position - 1
        if (
            any(isinstance(argument, ast.Starred) for argument in nodes.base.args)
            or any(keyword.arg is None for keyword in new_keywords)
            or not matcher.matches(
                values=BaseAndHead(
                    base=moved, head=[keyword.value for keyword in new_keywords]
                )
            )
        ):
            return False
        matcher.record(
            finding=KeywordConversion(
                target=CalleeResolution.resolved_target(
                    function=callees.base, scope=matcher.scope
                ),
                first_position=first_position,
                keywords=tuple(keyword.arg for keyword in new_keywords),
                callee=PythonSource.referenced_name(expression=callees.head)
                or ast.unparse(callees.head),
                line=nodes.head.lineno,
                calls_method=isinstance(callees.head, ast.Attribute),
            )
        )
        return True


class ParametersMadeKeywordOnly(DifferenceRule):
    """
    Allows a definition to make its trailing positional parameters keyword-only,
    keeping their names, annotations and defaults.
    """

    @classproperty
    def node_types(cls) -> tuple[type[ast.AST], ...]:
        return (ast.arguments,)

    @classmethod
    def matches_node(
        cls, *, nodes: BaseAndHead[ast.arguments], matcher: TreeMatcher
    ) -> bool:
        kept = len(nodes.head.args)
        moved = nodes.base.args[kept:]
        positional = [*nodes.base.posonlyargs, *nodes.base.args]
        defaults = [None] * (
            len(positional) - len(nodes.base.defaults)
        ) + nodes.base.defaults
        split = len(nodes.base.posonlyargs) + kept
        if moved and nodes.base.vararg is not None:
            return False
        if not (
            matcher.matches(
                values=BaseAndHead(
                    base=nodes.base.posonlyargs, head=nodes.head.posonlyargs
                )
            )
            and matcher.matches(
                values=BaseAndHead(base=nodes.base.args[:kept], head=nodes.head.args)
            )
            and matcher.matches(
                values=BaseAndHead(
                    base=[*moved, *nodes.base.kwonlyargs], head=nodes.head.kwonlyargs
                )
            )
            and matcher.matches(
                values=BaseAndHead(base=nodes.base.vararg, head=nodes.head.vararg)
            )
            and matcher.matches(
                values=BaseAndHead(base=nodes.base.kwarg, head=nodes.head.kwarg)
            )
            and matcher.matches(
                values=BaseAndHead(
                    base=[
                        default for default in defaults[:split] if default is not None
                    ],
                    head=nodes.head.defaults,
                )
            )
            and matcher.matches(
                values=BaseAndHead(
                    base=[*defaults[split:], *nodes.base.kw_defaults],
                    head=nodes.head.kw_defaults,
                )
            )
        ):
            return False
        if moved:
            matcher.record(finding=KeywordOnlyDefinition())
        return True


class DefinitionDecorators(DifferenceRule):
    """
    Allows a definition to add decorators referred to by plain names, and a class's
    dataclass decorator to gain ``kw_only=True``.
    """

    @classproperty
    def node_types(cls) -> tuple[type[ast.AST], ...]:
        return (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)

    @classmethod
    def matches_node(
        cls,
        *,
        nodes: BaseAndHead[ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef],
        matcher: TreeMatcher,
    ) -> bool:
        if isinstance(nodes.base, ast.ClassDef):
            matcher.enclosing_classes.append(nodes.base.name)
            fields_match = cls.matches_fields(
                nodes=nodes,
                matcher=matcher,
                skipped=frozenset({"decorator_list"}),
            )
            matcher.enclosing_classes.pop()
        else:
            matcher.parameter_types.append(
                PythonSource.annotated_parameters(function=nodes.base)
            )
            fields_match = cls.matches_fields(
                nodes=nodes,
                matcher=matcher,
                skipped=frozenset({"decorator_list"}),
            )
            matcher.parameter_types.pop()
        return fields_match and cls.matches_decorators(
            definitions=nodes, matcher=matcher
        )

    @classmethod
    def matches_decorators(
        cls,
        *,
        definitions: BaseAndHead[ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef],
        matcher: TreeMatcher,
    ) -> bool:
        """
        :param definitions: The same definition in each tree.
        :param matcher: The comparison in progress.
        :return: Whether the head keeps each of the base's decorators in order, but
            for allowed additions and the dataclass decorator gaining ``kw_only``.
        """
        remaining = list(definitions.base.decorator_list)
        for decorator in definitions.head.decorator_list:
            if remaining and matcher.attempt(
                values=BaseAndHead(base=remaining[0], head=decorator)
            ):
                remaining.pop(0)
            elif remaining and cls.adds_keyword_only(
                decorators=BaseAndHead(base=remaining[0], head=decorator),
                matcher=matcher,
            ):
                remaining.pop(0)
                matcher.record(finding=KeywordOnlyDefinition())
            elif isinstance(decorator, (ast.Name, ast.Attribute)):
                matcher.record(
                    finding=AddedDecorator(
                        name=PythonSource.referenced_name(expression=decorator),
                        line=decorator.lineno,
                    )
                )
            else:
                return False
        return not remaining

    @staticmethod
    def adds_keyword_only(
        *, decorators: BaseAndHead[ast.expr], matcher: TreeMatcher
    ) -> bool:
        """
        :param decorators: A decorator in the base tree, and the one in its place in the
            head tree.
        :param matcher: The comparison in progress.
        :return: Whether the head is the base's standard dataclass decorator with
            ``kw_only=True`` added to its options.
        """
        if not (
            isinstance(decorators.head, ast.Call)
            and not decorators.head.args
            and matcher.head_imports.refers_to(
                expression=decorators.head.func,
                module=DataclassName.MODULE,
                member=DataclassName.DECORATOR,
            )
        ):
            return False
        added = [
            keyword
            for keyword in decorators.head.keywords
            if keyword.arg == DataclassName.KEYWORD_ONLY
            and isinstance(keyword.value, ast.Constant)
            and keyword.value.value is True
        ]
        kept = [keyword for keyword in decorators.head.keywords if keyword not in added]
        if len(added) != 1:
            return False
        if not isinstance(decorators.base, ast.Call):
            return not kept and matcher.attempt(
                values=BaseAndHead(base=decorators.base, head=decorators.head.func)
            )
        return (
            not decorators.base.args
            and matcher.attempt(
                values=BaseAndHead(base=decorators.base.func, head=decorators.head.func)
            )
            and matcher.attempt(
                values=BaseAndHead(base=decorators.base.keywords, head=kept)
            )
        )


# %% the judgment


@dataclass(frozen=True, kw_only=True)
class KeywordArgumentComparison(PythonComparison):
    """
    Compares Python files as :class:`PythonComparison` does, also allowing the
    differences each :class:`DifferenceRule` finds, once each is proved against the base
    commit.
    """

    decorators: DecoratorPolicy = DecoratorPolicy()
    """
    Which decorated definitions of the base commit are read as written.
    """

    def code_changes(
        self, *, sources: BaseAndHead[PythonSource], context: JudgmentContext
    ) -> ChangeKinds | None:
        """
        :meth:`PythonComparison.code_changes`, also allowing the differences each
        :class:`DifferenceRule` finds once every one of them holds; code matching none
        gives the head line where it stops matching as the reason for review.
        """
        kinds = super().code_changes(sources=sources, context=context)
        if kinds is not None:
            return kinds
        base_tree = sources.base.code_tree(renames=context.renames)
        matcher = TreeMatcher(
            head_imports=sources.head.name_bindings_as_written,
            base_file_context=BaseFileContext(
                imports=NameScope.from_imports(
                    tree=sources.base.renamed_tree(renames=context.renames)
                ),
                file_definitions=DefinitionIndex(
                    search=SourceDefinitions(texts=(sources.base.text,))
                ),
                module=sources.base,
                checked_expressions=context.checked_expressions,
            ),
        )
        if not matcher.matches(
            values=BaseAndHead(
                base=base_tree, head=sources.head.code_tree(renames=RenameMap())
            )
        ):
            context.review_reasons.extend(
                UnprovenChange(line=line, changed_part=ChangedPart.CODE)
                for line in matcher.mismatched_lines[:1]
            )
            return None
        renames = context.renames
        evidence = ProofEvidence(
            signatures=BaseAndHead(
                base=SignatureReader(
                    definitions=context.definitions.base, decorators=self.decorators
                ),
                head=SignatureReader(
                    definitions=context.definitions.head, decorators=self.decorators
                ),
            ),
            renames=renames,
            member_renamer=context.member_renamer,
        )
        context.definitions.base.load(
            names=frozenset().union(
                *(
                    finding.looked_up_names(renames=renames)
                    for finding in matcher.findings
                )
            )
        )
        reasons = [
            reason
            for finding in matcher.findings
            if (reason := finding.unproven_reason(evidence=evidence)) is not None
        ]
        if reasons:
            context.review_reasons.extend(reasons)
            return None
        found: set[ChangeKind] = {finding.kind for finding in matcher.findings}
        if sources.base.code(renames=renames) != sources.base.code(renames=RenameMap()):
            found.add(MechanicalChange.RENAME)
        return frozenset(found)
