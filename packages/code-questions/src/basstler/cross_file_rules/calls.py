"""
What the calls of a repository call, and the name of the parameter each argument reaches.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from enum import StrEnum
from functools import cached_property
from pathlib import PurePosixPath

from basstler.class_property import classproperty
from basstler.code_catalogue.definitions import (
    AnyDefinition,
    Attribute,
    ClassDefinition,
    FunctionDefinition,
    Parameter,
    ParameterKind,
    StaticTruth,
)
from basstler.code_catalogue.python_source import ParsedSource
from basstler.code_catalogue.references import DeclaredType, DefinitionPlace
from basstler.code_catalogue.resolution import ModuleResolver, NameTarget
from basstler.cross_file_rules.code_bodies import CodeBody
from basstler.cross_file_rules.repository_code import RepositoryCode
from basstler.regular_expression import CharacterRange, RegularExpression

# %% the vocabulary


class ResolutionGap(StrEnum):
    """
    Why the parameters a call's arguments reach are not known.
    """

    UNKNOWN_CALLEE = "the source does not say what is called"
    """
    The called expression is no name the source leads to a definition.
    """

    OUTSIDE_REPOSITORY = "what is called is defined outside the repository"
    """
    The called name leads to another library or to Python itself.
    """

    DECORATED = "a decorator may change the signature"
    """
    The function has a decorator not known to keep it.
    """

    UNKNOWN_INITIALIZER = "the class's initializer is not known"
    """
    A base outside the repository, a metaclass or a field option decides it.
    """

    UNPACKED_ARGUMENTS = "the call unpacks a sequence"
    """
    A ``*`` argument hides how many parameters the ones after it skip.
    """

    TOO_MANY_ARGUMENTS = "the call passes more arguments than there are parameters"
    """
    The definition found is not the one that runs.
    """

    COLLECTED_ARGUMENTS = "a parameter collects the remaining arguments"
    """
    Naming the arguments before a ``*`` parameter's leaves no way to pass those.
    """

    DIFFERENT_OVERRIDES = "an override names the parameter differently"
    """
    The method that runs may be a subclass's, which the keyword would not fit.
    """


SIGNATURE_KEEPING_DECORATORS = frozenset(
    {
        "abc.abstractmethod",
        "builtins.classmethod",
        "builtins.staticmethod",
        "contextlib.contextmanager",
        "contextlib.asynccontextmanager",
        "functools.cache",
        "functools.lru_cache",
        "typing.override",
        "typing.final",
        "typing_extensions.override",
        "typing_extensions.final",
    }
)
"""
The decorators whose result takes the arguments the decorated function takes.
"""

RECEIVERS_WITH_CLASS = frozenset({"builtins.classmethod"})
"""
The decorators binding the first parameter to the class.
"""


# %% the parts of a call


class IdentifierWords:
    """
    The words an identifier is spelled in.
    """

    @classproperty
    def pattern(cls) -> re.Pattern[str]:
        """
        One word of an identifier, however its words are joined.

        >>> IdentifierWords.pattern.findall("StackBranch.base_name")
        ['Stack', 'Branch', 'base', 'name']
        """
        return RegularExpression.either(
            RegularExpression.sequence(
                CharacterRange.ASCII_UPPERCASE_LETTER.one_or_more(),
                RegularExpression.negative_lookahead(
                    CharacterRange.ASCII_LOWERCASE_LETTER
                ),
            ),
            RegularExpression.sequence(
                CharacterRange.ASCII_UPPERCASE_LETTER.optional(),
                CharacterRange.ASCII_LOWERCASE_LETTER.one_or_more(),
            ),
            CharacterRange.ASCII_DIGIT.one_or_more(),
        ).compiled()

    @classmethod
    def split(cls, identifier: str) -> frozenset[str]:
        """
        :param identifier: One or more identifiers.
        :return: Their words, in lower case.
        """
        return frozenset(word.lower() for word in cls.pattern.findall(identifier))


@dataclass(frozen=True)
class ReachedParameter:
    """
    The parameter an argument passed by position reaches.
    """

    name: str | None = None
    """
    Its name, ``None`` when it takes no keyword or is not known.
    """

    type_text: str | None = None
    """
    What it is annotated with, as written, ``None`` when it is not.
    """


@dataclass(frozen=True)
class PositionalArgument:
    """
    An argument a call passes by its position.
    """

    position: int
    """
    How many arguments the call passes before it.
    """

    text: str
    """
    The argument as written, spelled by :func:`ast.unparse`.
    """

    node: ast.expr = field(compare=False, repr=False)
    """
    The argument in its file's syntax tree.
    """

    parameter: ReachedParameter = ReachedParameter()
    """
    The parameter it reaches.
    """

    @property
    def is_nameable(self) -> bool:
        """
        Whether it can be passed by keyword.
        """
        return self.parameter.name is not None

    @cached_property
    def says_its_parameter(self) -> bool:
        """
        Whether the name it is read from, or the name it calls, holds every word of the
        parameter's name.
        """
        named = self.node
        while isinstance(named, ast.Call):
            named = named.func
        if not self.is_nameable or not isinstance(named, ast.Name | ast.Attribute):
            return False
        words = IdentifierWords.split(ast.unparse(named))
        return IdentifierWords.split(self.parameter.name) <= words

    @property
    def is_bare_constant(self) -> bool:
        """
        Whether it is ``None``, a truth value or a number, which say nothing by
        themselves.
        """
        return isinstance(self.node, ast.Constant) and not isinstance(
            self.node.value, str | bytes
        )


@dataclass(frozen=True)
class CallSite:
    """
    One call in the repository.
    """

    file: PurePosixPath
    """
    The file holding it.
    """

    line: int
    """
    Its first line.
    """

    caller: str
    """
    The qualified name of the definition whose body holds it.
    """

    callee: AnyDefinition | None
    """
    The function or class of the repository it calls.
    """

    arguments: tuple[PositionalArgument, ...]
    """
    The arguments passed by position.
    """

    gap: ResolutionGap | None
    """
    Why the parameters are not known, ``None`` when they are.
    """

    node: ast.Call = field(compare=False, repr=False)
    """
    The call in its file's syntax tree.
    """

    @property
    def nameable_arguments(self) -> tuple[PositionalArgument, ...]:
        """
        The arguments that can be passed by keyword.
        """
        return tuple(one for one in self.arguments if one.is_nameable)


@dataclass(frozen=True)
class Callee:
    """
    What a call runs.
    """

    definition: FunctionDefinition | ClassDefinition
    """
    The function, or the class it makes an instance of.
    """

    receives_instance: bool = False
    """
    Whether the first parameter is filled without an argument.
    """

    receiver_class: ClassDefinition | None = None
    """
    The class of the object a method is called on, whose subclasses may override it.
    """


# %% classes of expressions


@dataclass(frozen=True)
class ExpressionReader:
    """
    Decides what the expressions of one body refer to.
    """

    code: RepositoryCode
    """
    The repository.
    """

    body: CodeBody
    """
    The body.
    """

    @cached_property
    def resolver(self) -> ModuleResolver:
        """
        What follows the names of the body's file.
        """
        return ModuleResolver(self.body.module.scopes, self.code.reader.resolver)

    def target(self, expression: ast.expr) -> NameTarget | None:
        """
        :param expression: An expression of the body.
        :return: The definition its dotted name leads to, every alias followed.
        """
        path = ParsedSource.dotted_path(expression)
        if path is None:
            return None
        named = self.resolver.referred_to(
            path, self.body.context.scopes, self.body.context.reading_at(expression)
        )
        meaning = named.meaning if isinstance(named, NameTarget) else named
        return meaning if isinstance(meaning, NameTarget) else None

    def named_class(self, expression: ast.expr) -> ClassDefinition | None:
        """
        :param expression: An expression of the body.
        :return: The class of the repository it names.
        """
        target = self.target(expression)
        return target and self.class_at(
            DefinitionPlace(target.qualified_name, target.file)
        )

    def class_at(self, place: DefinitionPlace | None) -> ClassDefinition | None:
        """
        :param place: A definition's name and file.
        :return: The class of the repository defined there.
        """
        return place and self.code.hierarchy.by_place.get(place)

    def declared_class(
        self, declared: DeclaredType, receiver: ClassDefinition | None = None
    ) -> ClassDefinition | None:
        """
        :param declared: An annotation.
        :param receiver: What ``Self`` stands for in it.
        :return: The one class of the repository it names, with or without ``None``.
        """
        if declared.text is None:
            return None
        text = declared.text.removesuffix(" | None").partition("[")[0]
        reference = next((one for one in declared.references if one.text == text), None)
        if reference is None:
            return None
        if reference.definition == "typing.Self":
            return receiver
        return self.class_at(reference.place)

    # %%% the class of an object

    def class_of(self, expression: ast.expr) -> ClassDefinition | None:
        """
        :param expression: An expression of the body.
        :return: The class its value is declared or made to be, whose subclass it may be
            an instance of.
        """
        if isinstance(expression, ast.Name):
            return self.class_of_name(expression.id)
        if isinstance(expression, ast.Attribute):
            owner = self.class_of(expression.value)
            return owner and self.class_of_member(owner, expression.attr)
        if isinstance(expression, ast.Call):
            callee = self.callee(expression)
            if callee is None:
                return None
            if isinstance(callee.definition, ClassDefinition):
                return callee.definition
            return self.declared_class(
                callee.definition.signature.returned_type, callee.receiver_class
            )
        return None

    def class_of_name(self, name: str) -> ClassDefinition | None:
        """
        :param name: A name of the body.
        :return: The class of what it is bound to, when it is the function's receiver,
            an annotated parameter or a variable assigned once.
        """
        function = self.body.function
        if function is None:
            return None
        assigned = self.assigned_values.get(name, ())
        for parameter in self.parameters:
            if parameter.name != name:
                continue
            if assigned:
                return None
            if parameter.is_receiver:
                return self.class_at(self.body.owner)
            return self.declared_class(
                parameter.declared_type, self.class_at(self.body.owner)
            )
        if len(assigned) != 1 or assigned[0] is None:
            return None
        return self.class_of(assigned[0])

    def class_of_member(
        self, owner: ClassDefinition, name: str
    ) -> ClassDefinition | None:
        """
        :param owner: A class of the repository.
        :param name: An attribute or property of its instances.
        :return: The class of its value.
        """
        attribute = self.code.hierarchy.attribute(owner, name)
        if attribute is not None:
            return self.declared_class(attribute[1].declared_type, owner)
        method = self.code.hierarchy.method(owner, name)
        if method is None or not method.decorators:
            return None
        return self.declared_class(method.signature.returned_type, owner)

    @cached_property
    def parameters(self) -> tuple[Parameter, ...]:
        """
        The parameters of the function whose body it is.
        """
        definition = self.code.by_place.get(
            DefinitionPlace(self.body.name, self.body.module.file)
        )
        if not isinstance(definition, FunctionDefinition):
            return ()
        return definition.signature.parameters

    @cached_property
    def assigned_values(self) -> dict[str, tuple[ast.expr | None, ...]]:
        """
        What the body binds each of its variables to, ``None`` for anything but a plain
        assignment of a value to one name.
        """
        values: dict[str, tuple[ast.expr | None, ...]] = {}
        for node in self.body.own_nodes:
            plain = (
                isinstance(node, ast.Assign)
                and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)
            )
            if plain:
                name = node.targets[0].id
                values[name] = (*values.get(name, ()), node.value)
                continue
            for expression in CodeBody.expressions_of(node):
                for part in ast.walk(expression):
                    if isinstance(part, ast.Name) and isinstance(part.ctx, ast.Store):
                        values[part.id] = (*values.get(part.id, ()), None)
        return values

    # %%% what a call runs

    def callee(self, call: ast.Call) -> Callee | None:
        """
        :param call: A call of the body.
        :return: What it runs, ``None`` when the source does not say.
        """
        target = self.target(call.func)
        definition = target and self.code.by_place.get(
            DefinitionPlace(target.qualified_name, target.file)
        )
        if isinstance(definition, ClassDefinition):
            return Callee(definition)
        if isinstance(definition, FunctionDefinition) and definition.kind != "method":
            return Callee(definition)
        if not isinstance(call.func, ast.Attribute):
            return self.receiver_construction(call.func)
        name, value = call.func.attr, call.func.value
        named_class = self.named_class(value)
        if named_class is not None:
            method = self.code.hierarchy.method(named_class, name)
            return method and Callee(method, self.binds_class(method), named_class)
        if self.is_super(value):
            owner = self.class_at(self.body.owner)
            method = owner and self.code.hierarchy.method(owner, name, skipped=1)
            return method and Callee(method, not self.is_static(method))
        receiver = self.class_of(value)
        if receiver is None:
            return None
        method = self.code.hierarchy.method(receiver, name)
        return method and Callee(method, not self.is_static(method), receiver)

    def receiver_construction(self, called: ast.expr) -> Callee | None:
        """
        :param called: What a call calls.
        :return: The class made when it is the receiver of a class method.
        """
        is_class_receiver = (
            isinstance(called, ast.Name)
            and any(
                parameter.is_receiver and parameter.name == called.id
                for parameter in self.parameters
            )
            and called.id == "cls"
            and called.id not in self.assigned_values
        )
        owner = self.class_at(self.body.owner) if is_class_receiver else None
        return owner and Callee(owner, receiver_class=owner)

    @staticmethod
    def is_super(expression: ast.expr) -> bool:
        """
        :param expression: An expression.
        :return: Whether it is a plain ``super()``.
        """
        return (
            isinstance(expression, ast.Call)
            and isinstance(expression.func, ast.Name)
            and expression.func.id == "super"
            and not expression.args
        )

    @staticmethod
    def is_static(method: FunctionDefinition) -> bool:
        """
        :param method: A method.
        :return: Whether it takes neither an instance nor a class.
        """
        return not any(one.is_receiver for one in method.signature.parameters)

    @staticmethod
    def binds_class(method: FunctionDefinition) -> bool:
        """
        :param method: A method.
        :return: Whether calling it on its class fills its first parameter.
        """
        return any(
            decorator.definition in RECEIVERS_WITH_CLASS
            for decorator in method.decorators
        )


# %% the parameters a call reaches


@dataclass(frozen=True)
class CallReader:
    """
    Reads the calls of a repository that pass arguments by position.
    """

    code: RepositoryCode
    """
    The repository.
    """

    fewest_arguments: int = 2
    """
    How many positional arguments a call has at least to be read.
    """

    def calls(self) -> Iterator[CallSite]:
        """
        :return: Every call with at least :attr:`fewest_arguments`, file by file.
        """
        for body in self.code.bodies:
            reader = ExpressionReader(self.code, body)
            for node, bound in body.calls:
                if len(node.args) >= self.fewest_arguments:
                    yield self.call_site(reader, node, bound)

    def call_site(
        self, reader: ExpressionReader, node: ast.Call, bound: frozenset[str]
    ) -> CallSite:
        """
        :param reader: What reads the body holding the call.
        :param node: The call.
        :param bound: The names bound within the expression around it.
        :return: The call with what the source says of it.
        """
        path = next(
            (part.id for part in ast.walk(node.func) if isinstance(part, ast.Name)),
            None,
        )
        callee = None if path in bound else reader.callee(node)
        site = CallSite(
            file=reader.body.module.file,
            line=node.lineno,
            caller=reader.body.name,
            callee=callee and callee.definition,
            arguments=tuple(
                PositionalArgument(position, ast.unparse(one), one)
                for position, one in enumerate(node.args)
            ),
            gap=None,
            node=node,
        )
        if callee is None:
            target = None if path in bound else reader.target(node.func)
            is_outside = target is not None and target.file is None
            return replace(
                site,
                gap=ResolutionGap.OUTSIDE_REPOSITORY
                if is_outside
                else ResolutionGap.UNKNOWN_CALLEE,
            )
        reached = self.reached_parameters(callee, node)
        if isinstance(reached, ResolutionGap):
            return replace(site, gap=reached)
        return replace(
            site,
            arguments=tuple(
                replace(argument, parameter=parameter)
                for argument, parameter in zip(site.arguments, reached, strict=True)
            ),
        )

    def reached_parameters(
        self, callee: Callee, node: ast.Call
    ) -> tuple[ReachedParameter, ...] | ResolutionGap:
        """
        :param callee: What the call runs.
        :param node: The call.
        :return: The parameter each positional argument reaches, ``None`` for one that
            takes no keyword.
        """
        if any(isinstance(argument, ast.Starred) for argument in node.args):
            return ResolutionGap.UNPACKED_ARGUMENTS
        if isinstance(callee.definition, ClassDefinition):
            return self.initializer_parameters(callee, len(node.args))
        reached = self.function_parameters(callee.definition, callee, len(node.args))
        if isinstance(reached, ResolutionGap) or callee.receiver_class is None:
            return reached
        return self.parameters_every_override_names(callee, reached)

    def parameters_every_override_names(
        self, callee: Callee, reached: tuple[ReachedParameter, ...]
    ) -> tuple[ReachedParameter, ...] | ResolutionGap:
        """
        :param callee: A method called on an object.
        :param reached: The parameters the arguments reach in the method found.
        :return: The same parameters, unless an override names one differently.
        """
        overrides = self.code.hierarchy.overrides(
            callee.receiver_class, callee.definition.name
        )
        for override in overrides:
            others = self.function_parameters(override, callee, len(reached))
            if isinstance(others, ResolutionGap) or [one.name for one in others] != [
                one.name for one in reached
            ]:
                return ResolutionGap.DIFFERENT_OVERRIDES
        return reached

    @staticmethod
    def function_parameters(
        function: FunctionDefinition, callee: Callee, count: int
    ) -> tuple[ReachedParameter, ...] | ResolutionGap:
        """
        :param function: A function.
        :param callee: How it is called.
        :param count: How many arguments the call passes by position.
        :return: As :meth:`reached_parameters`.
        """
        if any(
            decorator.definition not in SIGNATURE_KEEPING_DECORATORS
            for decorator in function.decorators
        ):
            return ResolutionGap.DECORATED
        parameters = function.signature.parameters[callee.receives_instance :]
        positional = [
            one
            for one in parameters
            if one.kind
            in (ParameterKind.POSITIONAL_ONLY, ParameterKind.POSITIONAL_OR_KEYWORD)
        ]
        if count > len(positional):
            collects = any(
                one.kind is ParameterKind.REMAINING_POSITIONAL for one in parameters
            )
            return (
                ResolutionGap.COLLECTED_ARGUMENTS
                if collects
                else ResolutionGap.TOO_MANY_ARGUMENTS
            )
        return tuple(
            ReachedParameter(
                None if one.kind is ParameterKind.POSITIONAL_ONLY else one.name,
                one.declared_type.text,
            )
            for one in positional[:count]
        )

    def initializer_parameters(
        self, callee: Callee, count: int
    ) -> tuple[ReachedParameter, ...] | ResolutionGap:
        """
        :param callee: A class a call makes an instance of.
        :param count: How many arguments the call passes by position.
        :return: As :meth:`reached_parameters`.
        """
        hierarchy = self.code.hierarchy
        definition = callee.definition
        lineage = hierarchy.lineage(definition)
        makes_itself = any(
            "__new__" in hierarchy.methods.get(one.place, {}) for one in lineage.classes
        )
        if makes_itself or not self.is_plainly_made(definition):
            return ResolutionGap.UNKNOWN_INITIALIZER
        if callee.receiver_class is not None and hierarchy.subclasses.get(
            definition.place
        ):
            return ResolutionGap.DIFFERENT_OVERRIDES
        for owner in lineage.classes:
            initializer = hierarchy.methods.get(owner.place, {}).get("__init__")
            if initializer is not None:
                return self.function_parameters(
                    initializer, Callee(initializer, receives_instance=True), count
                )
            if hierarchy.is_dataclass(owner):
                return self.field_parameters(owner, count)
        return ResolutionGap.UNKNOWN_INITIALIZER

    def is_plainly_made(self, definition: ClassDefinition) -> bool:
        """
        :param definition: A class.
        :return: Whether its lineage alone decides how it is made.
        """
        hierarchy = self.code.hierarchy
        return hierarchy.lineage(definition).is_known and all(
            "metaclass" not in keyword
            for one in hierarchy.lineage(definition).classes
            for keyword in one.keywords
        )

    def field_parameters(
        self, definition: ClassDefinition, count: int
    ) -> tuple[ReachedParameter, ...] | ResolutionGap:
        """
        :param definition: A dataclass.
        :param count: How many arguments the call passes by position.
        :return: As :meth:`reached_parameters`.
        """
        fields = self.code.hierarchy.fields(definition)
        if not all(self.is_plain_field(one) for one in fields):
            return ResolutionGap.UNKNOWN_INITIALIZER
        if count > len(fields):
            return ResolutionGap.TOO_MANY_ARGUMENTS
        return tuple(
            ReachedParameter(one.name, one.declared_type.text) for one in fields[:count]
        )

    @staticmethod
    def is_plain_field(attribute: Attribute) -> bool:
        """
        :param attribute: A field of a dataclass.
        :return: Whether the initializer is known to take it by position.
        """
        options = attribute.dataclass_field
        if options is None:
            value = attribute.value or ""
            return "init=" not in value and "InitVar" not in (
                attribute.declared_type.text or ""
            )
        return (
            options.is_initialized is StaticTruth.YES
            and options.is_keyword_only is StaticTruth.NO
        )
