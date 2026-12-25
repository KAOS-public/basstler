"""
Following calls: what runs, with what, and what that means for the caller.
"""

from __future__ import annotations

import ast
from abc import ABC, abstractmethod
from collections.abc import Callable, Hashable, Iterable, Iterator, Mapping
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, field, replace
from types import MappingProxyType

from basstler.code_catalogue.effects.certainty import (
    Assumption,
    Certainty,
    OpenReason,
)
from basstler.code_catalogue.effects.class_table import (
    AnnotatedField,
    ClassEntry,
    DescribedBase,
    LinearBase,
    UndecidedBase,
)
from basstler.code_catalogue.effects.code_units import CodeUnit
from basstler.code_catalogue.effects.library import (
    GENERATOR,
    WORLD_CLASSES,
    BASE_EXCEPTION,
    OBJECT,
    LibraryFunction,
)
from basstler.code_catalogue.effects.object_reading import ObjectReading
from basstler.code_catalogue.effects.observations import (
    ArgumentUse,
    CallEdge,
    DeferredUse,
    ExceptionRaised,
    Guard,
    Handler,
    Observations,
    MethodLookup,
    PassedCount,
    PassedValue,
    SourceRead,
    UnitSummary,
    WorldChange,
)
from basstler.code_catalogue.effects.type_reading import NONE_TYPE
from basstler.code_catalogue.effects.knowledge import HELD_DEPTH, VariableTopic
from basstler.code_catalogue.effects.unit_state import ELEMENT, PROVED
from basstler.code_catalogue.effects.values import (
    NOTHING,
    UNDECIDED_OBJECT,
    ArgumentOrigin,
    ArgumentShape,
    ArgumentSource,
    ClassShape,
    CreatedOrigin,
    EnclosingVariableOrigin,
    EnclosingVariableSource,
    FunctionShape,
    InstanceShape,
    LibraryShape,
    ModuleValueOrigin,
    ObjectReference,
    Shape,
    Shapes,
    SuspendedShape,
    UnitKey,
    UnknownShape,
    Value,
    ValueSource,
    WorldPart,
    WorldSource,
    sources_of_caller,
    written_out,
)
from basstler.code_catalogue.references import DefinitionPlace
from basstler.code_catalogue.scopes import QualifiedNamePart

INITIALIZER = "__init__"
"""
The method running on a new instance.
"""

DATACLASS_FINISHER = "__post_init__"
"""
The method running on a new instance of a dataclass once its fields are filled.
"""

GENERATED_METHODS = frozenset(
    (
        "__eq__",
        "__hash__",
        "__repr__",
        "__str__",
        "__lt__",
        "__le__",
        "__gt__",
        "__ge__",
    )
)
"""
The methods the dataclass decorator may write, which run those of the fields.
"""

ORDER_METHODS = ("__lt__", "__le__", "__gt__", "__ge__")
"""
The comparisons :func:`functools.total_ordering` writes from one of them.
"""

HELD_OPERATIONS = MappingProxyType(
    {
        "__eq__": ("__eq__",),
        "__ne__": ("__eq__",),
        "__lt__": ("__eq__", "__lt__"),
        "__le__": ("__eq__", "__le__"),
        "__gt__": ("__eq__", "__gt__"),
        "__ge__": ("__eq__", "__ge__"),
        "__contains__": ("__eq__",),
        "__hash__": ("__hash__",),
        "__repr__": ("__repr__",),
        "__str__": ("__repr__",),
        "__format__": ("__repr__",),
        "__and__": ("__hash__", "__eq__"),
        "__or__": ("__hash__", "__eq__"),
        "__sub__": ("__hash__", "__eq__"),
        "__xor__": ("__hash__", "__eq__"),
    }
)
"""
The methods each method of a library's collection runs on what the collection holds.
"""

ABSTRACT_COLLECTIONS = "collections.abc."
"""
How the paths of the abstract collections start, whose methods run those of the class
inheriting them instead of handling what it holds themselves.
"""

EXPLICIT_METHODS = frozenset(
    (
        "__init__",
        "__new__",
        "__post_init__",
        "__init_subclass__",
        "__class_getitem__",
        "__set_name__",
        "__setattr__",
        "__delattr__",
        "__enter__",
        "__exit__",
        "__aenter__",
        "__aexit__",
        "__call__",
        "__del__",
    )
)
"""
The special methods a function of the library never runs on an object it is only given.
"""

LENGTH_METHODS = ("__len__", "__length_hint__")
"""
What tells how much room the elements of an object need.
"""

READING_MODES = frozenset("rbtU")
"""
The letters of a mode that opens a file only to read it.
"""

# %% arguments


@dataclass(frozen=True)
class CallArguments:
    """
    What a call passes.
    """

    positional: tuple[Value, ...] = ()
    """
    The arguments passed by position.
    """

    keywords: Mapping[str, Value] = field(default_factory=dict)
    """
    The arguments passed by name.
    """

    unpacked: Value | None = None
    """
    What a ``*`` or ``**`` argument passes to any parameter, ``None`` without one.
    """

    @classmethod
    def from_count(cls, passed: PassedCount) -> CallArguments:
        """
        :param passed: How many arguments a call passes.
        :return: As many, of which nothing else is known.
        """
        unknown = Value.unknown(OpenReason.UNKNOWN_CLASS)
        return cls(
            (unknown,) * passed.positional,
            dict.fromkeys(passed.keyword_names, unknown),
            unknown if passed.may_be_more else None,
        )

    @property
    def count(self) -> PassedCount:
        """
        How many these are, and which are passed by name.
        """
        return PassedCount(
            len(self.positional),
            tuple(sorted(self.keywords)),
            self.unpacked is not None,
        )

    @property
    def by_name(self) -> dict[str, Value]:
        """
        Every value passed to one parameter, by its position or keyword.
        """
        numbered = {str(index): value for index, value in enumerate(self.positional)}
        return numbered | dict(self.keywords)

    @property
    def values(self) -> tuple[Value, ...]:
        """
        Every value passed.
        """
        unpacked = () if self.unpacked is None else (self.unpacked,)
        return (*self.positional, *self.keywords.values(), *unpacked)

    def named(self, name: str) -> Iterator[Value]:
        """
        :param name: An argument as :class:`.library.LibraryFunction` names it.
        :return: The arguments so named.
        """
        is_single = len(self.positional) == 1 and self.unpacked is None
        if name == "*":
            yield from self.values
        elif name == "positional":
            yield from self.positional
            yield from () if self.unpacked is None else (self.unpacked,)
        elif name == "only":
            yield from self.positional if is_single else ()
            yield from () if self.unpacked is None else (self.unpacked,)
        elif name == "several":
            yield from () if is_single else self.positional
            yield from () if self.unpacked is None else (self.unpacked,)
        elif name.isdigit():
            yield from self.positional[int(name) : int(name) + 1]
            if int(name) >= len(self.positional) and self.unpacked is not None:
                yield self.unpacked
        elif name in self.keywords:
            yield self.keywords[name]
        elif self.unpacked is not None:
            yield self.unpacked


UNKNOWN_ARGUMENTS = CallArguments.from_count(PassedCount())
"""
What a call passes when nothing is known of it.
"""


def catching(class_path: str) -> Guard:
    """
    :param class_path: An exception that ends something Python does by itself.
    :return: What stands around the code that may raise it.
    """
    return Guard((Handler((DefinitionPlace(class_path),)),))


# %% calls


@dataclass
class CallReading(ObjectReading, ABC):
    """
    Follows calls.
    """

    suspended: dict[int, tuple[tuple[str, Value], ...]] = field(default_factory=dict)
    """
    The arguments of each call that only prepared code, by the number of its expression.
    """

    pending: set[Hashable] = field(default_factory=set)
    """
    The implicit calls being followed, so one that leads to itself ends.
    """

    # %%% calling a value

    def call(
        self,
        called: Value,
        arguments: CallArguments,
        node: ast.AST,
        called_name: str | None = None,
    ) -> Value:
        """
        Follow a call.

        :param called: What is called.
        :param arguments: What it is passed.
        :param node: The step calling it.
        :param called_name: The name of the method called on something unknown.
        :return: What the call gives.
        """
        self.assume(*called.assumptions)
        deciding = self.path.deciding
        if len(called.shapes) > 1:
            self.path.deciding |= called.sources
        results = [
            self.call_shape(shape, called, arguments, node, called_name)
            for shape in self.each_way(called.ordered_shapes)
        ]
        self.path.deciding = deciding
        if not results:
            return NOTHING
        given = results[0].joined(*results[1:]).decided_by(called.sources)
        return self.settled(given.resting_on(called))

    def call_shape(
        self,
        shape: Shape,
        called: Value,
        arguments: CallArguments,
        node: ast.AST,
        called_name: str | None,
    ) -> Value:
        """
        :param shape: One thing the called value may be.
        :param called: The called value.
        :param arguments: What it is passed.
        :param node: The step calling it.
        :param called_name: The name of the method called on something unknown.
        :return: What the call gives.
        """
        certainty = called.certainty
        if isinstance(shape, FunctionShape):
            unit = self.knowledge.units[shape.unit]
            return self.call_unit(unit, shape.receiver, arguments, node, certainty)
        if isinstance(shape, ClassShape):
            return self.construct(shape, arguments, node, certainty)
        if isinstance(shape, LibraryShape):
            is_in_library = self.is_in_library
            self.is_in_library = True
            given = self.call_library(shape, arguments, node, certainty)
            self.is_in_library = is_in_library
            return given
        if isinstance(shape, InstanceShape):
            return self.call_instance(shape, called, arguments, node)
        if isinstance(shape, ArgumentShape):
            self.defer(shape, called, ArgumentUse.CALL, node, passed=arguments.count)
            return self.call_unknown(
                OpenReason.CALLS_ARGUMENT, arguments, node, None, shape.name
            )
        if isinstance(shape, UnknownShape):
            return self.call_unknown(shape.reason, arguments, node, called_name)
        return NOTHING.joined(Value.unknown(OpenReason.UNREADABLE_SYNTAX))

    def call_unknown(
        self,
        reason: OpenReason,
        arguments: CallArguments,
        node: ast.AST,
        called_name: str | None = None,
        argument: str | None = None,
        receiver: Value | None = None,
        may_call_back: bool = True,
    ) -> Value:
        """
        Follow a call of something the source does not decide.

        :param reason: Why it is unknown.
        :param arguments: What it is passed.
        :param node: The step calling it.
        :param called_name: The name it is called by.
        :param argument: The parameter it comes from.
        :param receiver: The object whose method it is.
        :param may_call_back: Whether it can reach code of the commit.
        :return: What the call gives.
        """
        if self.through is None or self.is_in_library:
            self.leave_open(
                reason,
                node,
                called_name,
                may_call_back=may_call_back,
                argument=argument,
            )
        given = [*arguments.values, *([] if receiver is None else [receiver])]
        self.give_away(given)
        for value in given:
            self.note_handed_over(value, node)
        return Value.unknown(
            OpenReason.UNKNOWN_CLASS,
            frozenset().union(*(self.sources_within(value) for value in given)),
        )

    def note_handed_over(self, value: Value, node: ast.AST) -> None:
        """
        Record that something unknown may call a function it is given.

        :param value: What it is given.
        :param node: The step giving it.
        """
        for shape in value.ordered_shapes:
            receiver = shape.receiver if isinstance(shape, FunctionShape) else None
            if isinstance(shape, (FunctionShape, SuspendedShape)):
                self.knowledge.used_as_values.add(shape.unit)
                unit = self.knowledge.units[shape.unit]
                self.note_call(
                    CallEdge(shape.unit, self.bound_unknown(unit, receiver, node)),
                    node,
                    Certainty.resting_on((), (OpenReason.OUTSIDE_COMMIT,)),
                )

    def bound_unknown(
        self, unit: CodeUnit, receiver: Value | None, node: ast.AST
    ) -> tuple[tuple[str, PassedValue], ...]:
        """
        :param unit: A function called by something unknown.
        :param receiver: What it is bound to.
        :param node: The step handing it over.
        :return: What its parameters receive.
        """
        return tuple(
            (name, self.passed(value))
            for name, value in self.bound(
                unit, receiver, UNKNOWN_ARGUMENTS, node
            ).items()
        )

    def call_method(
        self, value: Value, name: str, arguments: CallArguments, node: ast.AST
    ) -> Value:
        """
        Follow the call of a method.

        :param value: The object.
        :param name: The method's name.
        :param arguments: What it is passed.
        :param node: The step calling it.
        :return: What the call gives.
        """
        value = self.having_attribute(value, name)
        self.assume(*value.assumptions)
        results: list[Value] = []
        for shape in self.each_way(value.ordered_shapes):
            if shape == NONE_TYPE and not name.startswith("__"):
                continue
            method = self.attribute_of(shape, self.instance(shape, value), name, node)
            if method is not None:
                method = replace(
                    method,
                    assumptions=method.assumptions
                    | value.assumptions
                    | (
                        {Assumption.BRANCHES_ARE_TAKEN}
                        if len(value.shapes) > 1
                        else set()
                    ),
                    reasons=method.reasons | value.reasons,
                )
                if not self.may_be_of_the_world(shape):
                    results.append(self.call(method, arguments, node, name))
                    continue
                known = frozenset(self.deferred)
                results.append(self.call(method, arguments, node, name))
                self.forget_annotated(value, known)
                self.defer(
                    shape, value, ArgumentUse.METHOD, node, (name,), arguments.count
                )
                continue
            argument = shape.name if isinstance(shape, ArgumentShape) else None
            if argument is not None:
                self.defer(
                    shape, value, ArgumentUse.METHOD, node, (name,), arguments.count
                )
            results.append(
                self.call_unknown(
                    OpenReason.UNKNOWN_CLASS, arguments, node, name, argument, value
                )
            )
        if not results:
            return NOTHING
        return self.settled(results[0].joined(*results[1:]).decided_by(value.sources))

    def forget_annotated(self, value: Value, known: frozenset[DeferredUse]) -> None:
        """
        Forget what the library's code for an annotated class does with its object,
        which a part of the outside world has code of its own for.

        :param value: The object.
        :param known: The uses to keep.
        """
        arguments = self.arguments_in(value)
        for one in self.deferred.keys() - known:
            if one.is_annotated and one.argument in arguments:
                del self.deferred[one]

    def call_instance(
        self,
        shape: InstanceShape,
        called: Value,
        arguments: CallArguments,
        node: ast.AST,
    ) -> Value:
        """
        Follow the call of an instance.

        :param shape: Its class.
        :param called: The instance.
        :param arguments: What it is passed.
        :param node: The step calling it.
        :return: What the call gives.
        """
        method = (
            self.attribute_of(shape, self.instance(shape, called), "__call__", node)
            if shape.class_place in self.knowledge.classes.entries
            else None
        )
        if method is not None and method.shapes:
            return self.call(method.resting_on(called), arguments, node, "__call__")
        return self.call_unknown(OpenReason.UNKNOWN_CLASS, arguments, node)

    # %%% calling the commit's code

    def call_function(
        self,
        unit: CodeUnit,
        receiver: Value | None,
        arguments: tuple[Value, ...] | None,
        node: ast.AST,
    ) -> Value:
        relied_on = NOTHING if receiver is None else self.decided_by_class(receiver)
        self.assume(*relied_on.assumptions)
        given = self.call_alternatives(
            [unit],
            receiver,
            CallArguments(arguments or ()),
            node,
            Certainty.resting_on(relied_on.assumptions, relied_on.reasons),
        )
        return NOTHING if given is None else given

    def call_unit(
        self,
        unit: CodeUnit,
        receiver: Value | None,
        arguments: CallArguments,
        node: ast.AST,
        certainty: Certainty | None = None,
    ) -> Value:
        """
        Follow the call of a function of the commit.

        :param unit: The function.
        :param receiver: What it is bound to.
        :param arguments: What it is passed.
        :param node: The step calling it.
        :param certainty: How certain it is that this function is called.
        :return: What the call gives.
        """
        passed = self.bound(unit, receiver, arguments, node)
        if unit.suspension is None:
            return self.run(
                unit,
                passed,
                node,
                certainty,
                lookup=None if receiver is None else self.lookup_of(node, unit),
            )
        if self.path.is_reached:
            self.observed.keep(
                self.observed.prepared,
                unit.key,
                self.occurrence(node, certainty or Certainty.resting_on()),
            )
        reference = self.created(node, str(unit.key.line))
        site = reference.origin.site
        known = dict(self.suspended.get(site, ()))
        self.suspended[site] = tuple(
            (name, value.joined(known[name]) if name in known else value)
            for name, value in passed.items()
        )
        for value in passed.values():
            self.put((reference,), ELEMENT, replace(value, shapes=frozenset()))
        return Value(
            frozenset((SuspendedShape(unit.key, unit.suspension, site),)),
            frozenset((reference,)),
            frozenset().union(*(value.sources for value in passed.values())),
        )

    def lookup_of(self, node: ast.AST, unit: CodeUnit) -> MethodLookup | None:
        """
        :param node: A step running a method.
        :param unit: The method.
        :return: How the class of the object decides that it runs this one, ``None``
            where the step does not say.
        """
        name = unit.node.name
        read = node.func if isinstance(node, ast.Call) else node
        if name in (INITIALIZER, "__new__") and self.is_own_class(read):
            return MethodLookup(name, is_of_new_object=True)
        if (
            not isinstance(read, ast.Attribute)
            or read.attr != name
            or QualifiedNamePart.is_private(name)
        ):
            return None
        if isinstance(read.value, (ast.Name, ast.Attribute)):
            return MethodLookup(name)
        if self.is_plain_super(read.value):
            return MethodLookup(name, after=self.unit.class_place)
        return None

    def is_own_class(self, node: ast.AST) -> bool:
        """
        :param node: What a step calls.
        :return: Whether it is the class the method being read was called on.
        """
        return (
            isinstance(node, ast.Name)
            and self.unit.is_class_method
            and self.arguments_in(self.path.variables.get(node.id, NOTHING))
            == {self.unit.receiver_name}
        )

    def is_plain_super(self, node: ast.expr) -> bool:
        """
        :param node: What a method is read from.
        :return: Whether it is ``super()`` in a method.
        """
        return (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and not node.args
            and self.outside_path(node.func) == "builtins.super"
            and self.unit.class_place is not None
        )

    def bound(
        self,
        unit: CodeUnit,
        receiver: Value | None,
        arguments: CallArguments,
        node: ast.AST,
    ) -> dict[str, Value]:
        """
        :param unit: A function.
        :param receiver: What it is bound to.
        :param arguments: What it is passed.
        :param node: The step calling it.
        :return: What each of its parameters receives.
        """
        declared = unit.node.args
        positional = [*declared.posonlyargs, *declared.args]
        given = [*([] if receiver is None else [receiver]), *arguments.positional]
        keywords = dict(arguments.keywords)
        found: dict[str, Value] = {}
        defaults: list[ast.expr | None] = [
            *[None] * (len(positional) - len(declared.defaults)),
            *declared.defaults,
        ]
        for position, parameter in enumerate(positional):
            if position < len(given):
                found[parameter.arg] = given[position]
            elif parameter.arg in keywords:
                found[parameter.arg] = keywords.pop(parameter.arg)
            else:
                found[parameter.arg] = self.omitted(unit, arguments, defaults[position])
        for parameter, default in zip(
            declared.kwonlyargs, declared.kw_defaults, strict=True
        ):
            found[parameter.arg] = (
                keywords.pop(parameter.arg)
                if parameter.arg in keywords
                else self.omitted(unit, arguments, default)
            )
        rest = given[len(positional) :]
        if declared.vararg is not None:
            found[declared.vararg.arg] = self.collected(
                "builtins.tuple", rest, arguments, unit, node
            )
        if declared.kwarg is not None:
            found[declared.kwarg.arg] = self.collected(
                "builtins.dict", list(keywords.values()), arguments, unit, node
            )
        return found

    def omitted(
        self, unit: CodeUnit, arguments: CallArguments, default: ast.expr | None
    ) -> Value:
        """
        :param unit: The function called.
        :param arguments: What a call passes.
        :param default: The default of a parameter it does not name.
        :return: What the parameter receives.
        """
        found = NOTHING
        if default is not None:
            given = self.evaluated_elsewhere(
                default, unit.reader, unit.signature_context
            )
            found = self.settled(
                replace(given, references=frozenset((UNDECIDED_OBJECT,)))
            )
        if arguments.unpacked is not None or default is None:
            found = found.joined(
                arguments.unpacked or Value.unknown(OpenReason.UNKNOWN_CLASS)
            )
        return found

    def collected(
        self,
        class_path: str,
        values: list[Value],
        arguments: CallArguments,
        unit: CodeUnit,
        node: ast.AST,
    ) -> Value:
        """
        :param class_path: What a ``*`` or ``**`` parameter collects into.
        :param values: The arguments no other parameter takes.
        :param arguments: Everything the call passes.
        :param unit: The function called.
        :param node: The step calling it.
        :return: The collection.
        """
        held = [*values, *([] if arguments.unpacked is None else [arguments.unpacked])]
        inside = held[0].joined(*held[1:]) if held else NOTHING
        reference = self.created(node, f"{unit.key} {class_path}")
        for one in held:
            self.keep_in_collection(one, node)
            self.put((reference,), ELEMENT, replace(one, shapes=frozenset()))
        arguments_of = (
            (inside.shapes,)
            if class_path == "builtins.tuple"
            else (
                frozenset((InstanceShape(DefinitionPlace("builtins.str")),)),
                inside.shapes,
            )
        )
        return Value(
            frozenset((InstanceShape(DefinitionPlace(class_path), arguments_of),)),
            frozenset((reference,)),
            inside.sources,
            inside.assumptions,
            inside.reasons,
        )

    def run(
        self,
        unit: CodeUnit,
        passed: Mapping[str, Value],
        node: ast.AST,
        certainty: Certainty | None = None,
        gives_elements: bool = False,
        lookup: MethodLookup | None = None,
    ) -> Value:
        """
        Follow the running of a unit's code.

        :param unit: The unit.
        :param passed: What its parameters receive.
        :param node: The step running it.
        :param certainty: How certain it is that this unit runs.
        :param gives_elements: Whether what it yields is asked for, not what it returns.
        :param lookup: As :attr:`CallEdge.lookup`.
        :return: What it gives.
        """
        certainty = certainty or Certainty.resting_on()
        if unit.remembers_result:
            for value in () if unit.is_property else passed.values():
                self.use_as_key(value, node)
            certainty = Certainty.resting_on(
                (*certainty.assumptions, Assumption.BRANCHES_ARE_TAKEN),
                certainty.reasons,
            )
        variables = self.seen_variables(unit)
        self.note_call(
            CallEdge(
                unit.key,
                tuple((name, self.passed(value)) for name, value in passed.items()),
                tuple((name, self.passed(value)) for name, value in variables.items()),
                self.through,
                lookup,
            ),
            node,
            certainty,
        )
        summary = self.summary_of(unit)
        if summary is None:
            self.path.is_reached = False
            return NOTHING
        translation = Translation(self, passed, variables, self.created(node, "result"))
        self.apply_stored(summary, translation)
        self.apply_deferred(unit, summary, passed, node)
        translation = translation.renewed()
        given = summary.elements if gives_elements else summary.result
        if not given.is_reached:
            self.path.is_reached = self.path.is_reached and gives_elements
            return NOTHING
        if any(isinstance(one.origin, CreatedOrigin) for one in given.references):
            self.put((translation.created,), None, translation.value(summary.held))
        result = self.settled(translation.value(given))
        result = self.with_returned_parts(result, given, passed)
        if unit.remembers_result:
            return self.remembered(result, unit, passed)
        return result

    def with_returned_parts(
        self, result: Value, given: Value, passed: Mapping[str, Value]
    ) -> Value:
        """
        :param result: What a call gives.
        :param given: The same as the called unit tells it.
        :param passed: What its parameters receive.
        :return: The result, also being the parts of the outside world passed for the
            parameters the unit gives back.
        """
        parts = [
            self.parts_of_the_world(passed[name])
            for name in self.arguments_in(given) & passed.keys()
        ]
        shapes = frozenset().union(
            *(
                part.shapes
                for part in parts
                if any(map(self.may_be_of_the_world, given.shapes))
            )
        )
        return replace(result, shapes=result.shapes | shapes) if shapes else result

    def remembered(
        self, result: Value, unit: CodeUnit, passed: Mapping[str, Value]
    ) -> Value:
        """
        :param result: What a call gives.
        :param unit: The function called, which keeps what it gave.
        :param passed: What its parameters receive.
        :return: The result, which others may hold too.
        """
        if all(self.is_immutable(shape) for shape in result.shapes):
            return result
        keeper = (
            passed[unit.receiver_name].references
            if unit.is_property
            else (ObjectReference(ModuleValueOrigin(unit.key.place)),)
        )
        return replace(
            result,
            references=result.references.union(
                replace(reference, is_within=True) for reference in keeper
            ),
        )

    @abstractmethod
    def summary_of(self, unit: CodeUnit) -> UnitSummary | None:
        """
        :param unit: A unit called.
        :return: What is known of it, ``None`` when nothing is yet.
        """

    def seen_variables(self, unit: CodeUnit) -> dict[str, Value]:
        """
        :param unit: A unit called.
        :return: What the variables of this unit it sees as enclosing ones hold.
        """
        around = unit.enclosing
        while around is not None and around != self.unit.key:
            around = self.knowledge.units[around].enclosing
        return dict(self.path.variables) if around is not None else {}

    def apply_stored(self, summary: UnitSummary, translation: Translation) -> None:
        """
        Put into objects what a called unit put there.

        :param summary: What is known of the unit.
        :param translation: What turns its objects into this unit's.
        """
        translated = [
            (
                translation.references(frozenset((ObjectReference(stored.target),))),
                stored.attribute,
                translation.value(stored.value),
            )
            for stored in summary.stored
        ]
        for targets, attribute, value in translated:
            self.put(targets, attribute, value)

    def apply_deferred(
        self,
        unit: CodeUnit,
        summary: UnitSummary,
        passed: Mapping[str, Value],
        node: ast.AST,
    ) -> None:
        """
        Follow what a called unit does with the arguments whose class only this one
        knows.

        :param unit: The called unit.
        :param summary: What is known of it.
        :param passed: What it was passed.
        :param node: The step calling it.
        """
        self.tell_passed_parts(unit, summary, passed)
        around, is_in_library = self.through, self.is_in_library
        followed = self.followed
        self.through, self.is_in_library = unit.key, False
        reached = self.path.is_reached
        for deferred in sorted(summary.deferred, key=written_out):
            value = passed.get(deferred.argument, NOTHING)
            if deferred.is_annotated:
                value = self.left_to_callers(value, deferred, node)
            step = (unit.key, deferred, value.shapes)
            if not value.shapes or step in self.pending:
                continue
            self.pending.add(step)
            self.followed = deferred
            with self.within(*deferred.guards):
                USES[deferred.use](self, value, deferred, node)
            self.pending.discard(step)
            self.path.is_reached = reached
        self.through, self.is_in_library = around, is_in_library
        self.followed = followed

    def tell_passed_parts(
        self, unit: CodeUnit, summary: UnitSummary, passed: Mapping[str, Value]
    ) -> None:
        """
        Tell a called unit which parts of the outside world it is passed, where its
        annotations do not.

        :param unit: The called unit.
        :param summary: What is known of it.
        :param passed: What it was passed.
        """
        names = {one.argument for one in summary.deferred if one.is_annotated}
        if unit.key in self.knowledge.enclosing_units:
            names |= passed.keys()
        for name in names & passed.keys():
            parts = self.parts_not_annotated(passed[name]).joined(
                *map(self.passed_parts, self.arguments_in(passed[name]))
            )
            if parts.shapes:
                self.knowledge.add(VariableTopic(unit.key, name), parts)

    def passed_parts(self, name: str) -> Value:
        """
        :param name: A parameter of this unit.
        :return: The parts of the outside world some caller passes for it.
        """
        return self.parts_not_annotated(
            self.knowledge.value(VariableTopic(self.unit.key, name), self.unit.key)
        )

    def follow_passed_parts(self) -> None:
        """
        Follow what this unit does itself with the parts of the outside world its
        callers pass, apart from what it does for every caller.
        """
        everyone, self.observed = self.observed, Observations()
        self.path.is_reached = True
        for deferred, node in list(self.deferred.items()):
            parts = self.passed_parts(deferred.argument)
            if not parts.shapes:
                continue
            argument = Value(
                parts.shapes,
                frozenset((ObjectReference(ArgumentOrigin(deferred.argument)),)),
                frozenset((ArgumentSource(deferred.argument),)),
                parts.assumptions,
            )
            self.through, self.followed = self.unit.key, deferred
            with self.within(*deferred.guards):
                USES[deferred.use](self, argument, deferred, node)
            self.path.is_reached = True
        self.through = self.followed = None
        self.for_some_callers, self.observed = self.observed, everyone

    def left_to_callers(
        self, value: Value, deferred: DeferredUse, node: ast.AST
    ) -> Value:
        """
        Hand a use the annotation tells of on to the callers of this unit, as far as
        only they know whether the argument is a part of the outside world.

        :param value: The argument.
        :param deferred: The use.
        :param node: The step passing it.
        :return: What of the argument is known to be such a part.
        """
        known = (
            self.parts_not_annotated(value)
            if deferred.use is ArgumentUse.KEEP
            else self.parts_of_the_world(value)
        )
        if known != value:
            for name in self.arguments_in(value):
                self.deferred.setdefault(replace(deferred, argument=name), node)
        return known

    def use_by_calling(
        self, value: Value, deferred: DeferredUse, node: ast.AST
    ) -> None:
        """
        Follow a called unit calling its argument.

        :param value: The argument.
        :param deferred: The use.
        :param node: The step passing it.
        """
        self.assume(Assumption.OPERATIONS_ARE_PLAIN)
        self.call(value, CallArguments.from_count(deferred.passed), node)

    def use_method(self, value: Value, deferred: DeferredUse, node: ast.AST) -> None:
        """
        Follow a called unit calling a method of its argument.

        :param value: The argument.
        :param deferred: The use.
        :param node: The step passing it.
        """
        self.assume(Assumption.OPERATIONS_ARE_PLAIN)
        self.call_method(
            value,
            deferred.names[0],
            CallArguments.from_count(deferred.passed),
            node,
        )

    def use_operator(self, value: Value, deferred: DeferredUse, node: ast.AST) -> None:
        """
        Follow a called unit applying an operator to its argument.

        :param value: The argument.
        :param deferred: The use.
        :param node: The step passing it.
        """
        if deferred.names == ("__contains__",):
            self.ask_whether_holds(value, UNKNOWN_ARGUMENTS, node)
        else:
            self.operate(value, deferred.names, UNKNOWN_ARGUMENTS, node)

    def ask_whether_holds(
        self, container: Value, arguments: CallArguments, node: ast.AST
    ) -> frozenset[ValueSource]:
        """
        Follow the code of a container that is asked whether it holds something.

        :param container: The container.
        :param arguments: What is looked for.
        :param node: The step asking.
        :return: What decides the answer besides them.
        """
        sources: set[ValueSource] = set()
        for shape in self.each_way(container.ordered_shapes):
            one = self.instance(shape, container)
            given = self.operate(one, ("__contains__",), arguments, node)
            if given is None:
                with self.perhaps():
                    given = self.iterate(one, node)
            sources |= given.sources
        return frozenset(sources)

    def use_attribute(self, value: Value, deferred: DeferredUse, node: ast.AST) -> None:
        """
        Follow a called unit reading an attribute of its argument.

        :param value: The argument.
        :param deferred: The use.
        :param node: The step passing it.
        """
        self.attribute(value, deferred.names[0], node)

    def use_by_iterating(
        self, value: Value, deferred: DeferredUse, node: ast.AST
    ) -> None:
        """
        Follow a called unit iterating over its argument.

        :param value: The argument.
        :param deferred: The use.
        :param node: The step passing it.
        """
        self.iterate(value, node, deferred.use)

    def use_by_entering(
        self, value: Value, deferred: DeferredUse, node: ast.AST
    ) -> None:
        """
        Follow a called unit using its argument in a ``with`` statement.

        :param value: The argument.
        :param deferred: The use.
        :param node: The step passing it.
        """
        self.enter(value, node)

    def use_by_entering_asynchronously(
        self, value: Value, deferred: DeferredUse, node: ast.AST
    ) -> None:
        """
        Follow a called unit using its argument in an ``async with`` statement.

        :param value: The argument.
        :param deferred: The use.
        :param node: The step passing it.
        """
        self.enter(value, node, is_asynchronous=True)

    def use_by_awaiting(
        self, value: Value, deferred: DeferredUse, node: ast.AST
    ) -> None:
        """
        Follow a called unit awaiting its argument.

        :param value: The argument.
        :param deferred: The use.
        :param node: The step passing it.
        """
        self.wait_for(value, node)

    def use_by_keeping(
        self, value: Value, deferred: DeferredUse, node: ast.AST
    ) -> None:
        """
        Follow a called unit assigning its argument to a field.

        :param value: The argument.
        :param deferred: The use.
        :param node: The step passing it.
        """
        self.keep_in_field(deferred.names[0], deferred.keeper, value, node)

    def use_by_collecting(
        self, value: Value, deferred: DeferredUse, node: ast.AST
    ) -> None:
        """
        Follow a called unit putting its argument into a collection.

        :param value: The argument.
        :param deferred: The use.
        :param node: The step passing it.
        """
        self.keep_in_collection(value, node)

    def use_by_changing(
        self, value: Value, deferred: DeferredUse, node: ast.AST
    ) -> None:
        """
        Follow a called unit applying an augmented assignment to its argument.

        :param value: The argument.
        :param deferred: The use.
        :param node: The step passing it.
        """
        self.change_in_place(value, deferred.names[0], node)

    # %%% creating instances

    def construct(
        self,
        shape: ClassShape,
        arguments: CallArguments,
        node: ast.AST,
        certainty: Certainty,
    ) -> Value:
        """
        Follow the creation of an instance.

        :param shape: The class.
        :param arguments: What it is passed.
        :param node: The step creating it.
        :param certainty: How certain it is that this class is called.
        :return: The instance.
        """
        place = shape.class_place
        classes = self.knowledge.classes
        order = classes.lookup_order(place)
        instance_shape = InstanceShape(place, is_exact=shape.is_exact)
        if self.is_enumeration(place):
            self.note_possible_raise("builtins.ValueError", node)
            entry = self.first_defining(shape, "_missing_")
            units = (
                entry.functions["_missing_"] if isinstance(entry, ClassEntry) else ()
            )
            with self.perhaps():
                self.call_alternatives(
                    [*units], Value.of(shape), arguments, node, certainty
                )
            return Value.of(instance_shape)
        reference = self.created(node, place.qualified_name)
        sources = frozenset().union(
            *(self.sources_within(value) for value in arguments.values)
        )
        instance = Value(frozenset((instance_shape,)), frozenset((reference,)), sources)
        entries = [one for one in order if isinstance(one, ClassEntry)]
        is_generated = any(entry.is_rewritten for entry in entries) or any(
            "__init_subclass__" in entry.functions for entry in entries[1:]
        )
        if is_generated:
            self.leave_open(
                OpenReason.GENERATED_CODE, node, f"{place.qualified_name}.__init__"
            )
            self.give_away((instance, *arguments.values))
            certainty = certainty.combined_with(
                Certainty.resting_on((), (OpenReason.GENERATED_CODE,))
            )
        instance = self.allocate(shape, instance, arguments, node, certainty)
        of_other_classes = {
            one
            for one in instance.shapes
            if not isinstance(one, InstanceShape)
            or not classes.is_subclass(one.class_place, place)
        }
        is_never_of_class = of_other_classes == instance.shapes and all(
            isinstance(one, InstanceShape) and one.is_exact for one in of_other_classes
        )
        if instance.is_reached and not is_never_of_class:
            with self.skipped_if(bool(of_other_classes)):
                self.initialize(shape, instance, arguments, node, certainty)
            self.note_finalizer(shape, instance, node)
        return instance

    def note_finalizer(self, shape: ClassShape, instance: Value, node: ast.AST) -> None:
        """
        Record that the ``__del__`` of a new instance runs at some time.

        :param shape: The class.
        :param instance: The instance.
        :param node: The step creating it.
        """
        entry = self.first_defining(shape, "__del__")
        units = entry.functions["__del__"] if isinstance(entry, ClassEntry) else ()
        for unit in units:
            self.knowledge.used_as_values.add(unit.key)
            with self.perhaps(), self.within(catching(BASE_EXCEPTION)):
                self.note_call(
                    CallEdge(unit.key, self.bound_unknown(unit, instance, node)),
                    node,
                    Certainty.resting_on((), (OpenReason.RUN_WHEN_DISCARDED,)),
                )

    def allocate(
        self,
        shape: ClassShape,
        instance: Value,
        arguments: CallArguments,
        node: ast.AST,
        certainty: Certainty,
    ) -> Value:
        """
        Follow the ``__new__`` a class has in the commit.

        :param shape: The class.
        :param instance: What it gives where the commit defines none.
        :param arguments: What the class is passed.
        :param node: The step creating the instance.
        :param certainty: How certain it is that this class is called.
        :return: The new instance, nothing when no path gives one.
        """
        entry = self.first_defining(shape, "__new__")
        units = entry.functions["__new__"] if isinstance(entry, ClassEntry) else ()
        given = self.call_alternatives(
            [*units, *self.overriding_units(shape, "__new__")],
            Value.of(shape),
            arguments,
            node,
            certainty,
        )
        if given is None:
            return instance
        known = frozenset(
            one for one in given.shapes if not isinstance(one, UnknownShape)
        )
        if not given.is_reached:
            return NOTHING if units else instance
        if units and known == given.shapes:
            return given
        return replace(given, shapes=known).joined(instance)

    def initialize(
        self,
        shape: ClassShape,
        instance: Value,
        arguments: CallArguments,
        node: ast.AST,
        certainty: Certainty,
    ) -> None:
        """
        Follow the initializer of a class.

        :param shape: The class.
        :param instance: The new instance.
        :param arguments: What the class is passed.
        :param node: The step creating the instance.
        :param certainty: How certain it is that this class is called.
        """
        entry = self.first_defining(shape, INITIALIZER)
        units: tuple[CodeUnit, ...] = ()
        if isinstance(entry, UndecidedBase):
            path = entry.path and f"{entry.path}.{INITIALIZER}"
            self.call_unknown(
                OpenReason.OUTSIDE_COMMIT if path else OpenReason.UNKNOWN_BASE,
                arguments,
                node,
                path,
                receiver=instance,
            )
        elif isinstance(entry, DescribedBase):
            self.fill_described(entry, instance.references, arguments)
            self.finish_described(entry, instance, node, certainty)
        elif INITIALIZER in entry.functions:
            units = entry.functions[INITIALIZER]
        else:
            self.fill_dataclass(shape.class_place, instance, arguments, node, certainty)
        self.call_alternatives(
            [*units, *self.overriding_units(shape, INITIALIZER)],
            instance,
            arguments,
            node,
            certainty,
        )

    def first_defining(self, shape: ClassShape, name: str) -> LinearBase:
        """
        :param shape: A class called.
        :param name: ``__new__`` or ``__init__``.
        :return: The first class it inherits the method from, or whose base may have it.
        """
        order = self.knowledge.classes.lookup_order(shape.class_place)
        return next(
            (
                base
                for base in order
                if not isinstance(base, ClassEntry)
                or name in base.functions
                or (name == INITIALIZER and base.has_generated_initializer)
            ),
            order[-1],
        )

    def overriding_units(self, shape: ClassShape, name: str) -> list[CodeUnit]:
        """
        :param shape: A class called.
        :param name: The name of a method.
        :return: The functions subclasses the class may stand for define by that name.
        """
        if shape.is_exact:
            return []
        self.assume(Assumption.SUBCLASSES_ARE_KNOWN)
        return [
            unit
            for entry in self.knowledge.subclass_choice.overriding(shape, name)
            for unit in entry.functions.get(name, ())
        ]

    def call_alternatives(
        self,
        units: list[CodeUnit],
        receiver: Value | None,
        arguments: CallArguments,
        node: ast.AST,
        certainty: Certainty,
    ) -> Value | None:
        """
        Follow the call of one of several methods.

        :param units: The methods.
        :param receiver: What each is bound to, ``None`` for nothing.
        :param arguments: What it is passed.
        :param node: The step calling it.
        :param certainty: How certain it is that one of them is called.
        :return: What the call gives, ``None`` without any method.
        """
        if not units:
            return None
        called = Value(
            frozenset(FunctionShape(unit.key, receiver=receiver) for unit in units),
            assumptions=frozenset(certainty.assumptions),
            reasons=frozenset(certainty.reasons),
        )
        return self.call(
            self.perhaps_replaced(called, units), arguments, node, units[0].node.name
        )

    def fill_described(
        self,
        base: DescribedBase,
        references: Iterable[ObjectReference],
        arguments: CallArguments,
    ) -> None:
        """
        Follow the initializer a class inherits from the library, which keeps what it is
        given.

        :param base: The library's class.
        :param references: The new instance.
        :param arguments: What it is passed.
        """
        for value in arguments.values:
            self.put(references, None, value)

    def fill_dataclass(
        self,
        place: DefinitionPlace,
        instance: Value,
        arguments: CallArguments,
        node: ast.AST,
        certainty: Certainty,
    ) -> None:
        """
        Follow the initializer the dataclass decorator writes.

        :param place: The class.
        :param instance: The new instance.
        :param arguments: What it is passed.
        :param node: The step creating it.
        :param certainty: How certain it is that this class is called.
        """
        order = [
            entry
            for entry in self.knowledge.classes.lookup_order(place)
            if isinstance(entry, ClassEntry)
        ]
        fields: dict[str, tuple[AnnotatedField, ClassEntry]] = {}
        for entry in reversed(order):
            if entry.is_dataclass:
                fields |= {
                    name: (one, entry)
                    for name, one in entry.fields.items()
                    if one.context is entry.code.body
                }
        remaining = list(arguments.positional)
        for name, (declared, entry) in fields.items():
            factory = self.default_factory(declared)
            if name in arguments.keywords or remaining:
                given = arguments.keywords.get(name) or remaining.pop(0)
                self.put(instance.references, name, given)
                self.keep_in_field(name, entry.place, given, node)
            elif arguments.unpacked is not None:
                self.put(instance.references, name, arguments.unpacked)
            elif factory is not None:
                made = self.call(
                    self.evaluated_elsewhere(
                        factory, entry.code.reader, entry.code.body
                    ),
                    CallArguments(),
                    node,
                )
                self.put(instance.references, name, made)
        for base in self.knowledge.classes.lookup_order(place):
            if isinstance(base, DescribedBase):
                self.finish_described(base, instance, node, certainty)
            elif isinstance(base, UndecidedBase):
                self.call_unknown(
                    OpenReason.OUTSIDE_COMMIT if base.path else OpenReason.UNKNOWN_BASE,
                    CallArguments(),
                    node,
                    base.path and f"{base.path}.{DATACLASS_FINISHER}",
                    receiver=instance,
                )
            for unit in (
                base.functions.get(DATACLASS_FINISHER, ())
                if isinstance(base, ClassEntry)
                else ()
            ):
                self.call_alternatives(
                    [unit], instance, CallArguments(), node, certainty
                )
                return

    def finish_described(
        self,
        base: DescribedBase,
        instance: Value,
        node: ast.AST,
        certainty: Certainty,
    ) -> None:
        """
        Follow what a class of the library runs of a new instance's own methods.

        :param base: The library's class.
        :param instance: The new instance.
        :param node: The step creating it.
        :param certainty: How certain it is that this class is called.
        """
        if base.path == OBJECT:
            return
        for name in (INITIALIZER, DATACLASS_FINISHER):
            path = f"{base.path}.{name}"
            described = self.knowledge.library.functions.get(path)
            if described is not None:
                self.call_described(
                    described,
                    LibraryShape(path, receiver=instance),
                    CallArguments(),
                    node,
                    certainty,
                )

    @staticmethod
    def default_factory(declared: AnnotatedField) -> ast.expr | None:
        """
        :param declared: A field of a dataclass.
        :return: What its default is made by, ``None`` without such a function.
        """
        if not isinstance(declared.default, ast.Call):
            return None
        return next(
            (
                keyword.value
                for keyword in declared.default.keywords
                if keyword.arg == "default_factory"
            ),
            None,
        )

    # %%% the library

    def call_library(
        self,
        shape: LibraryShape,
        arguments: CallArguments,
        node: ast.AST,
        certainty: Certainty,
    ) -> Value:
        """
        Follow the call of something outside the commit.

        :param shape: What is called.
        :param arguments: What it is passed.
        :param node: The step calling it.
        :param certainty: How certain it is that this is called.
        :return: What the call gives.
        """
        library = self.knowledge.library
        path = shape.path
        self.note_outside_call(path, node, certainty)
        if shape.receiver is not None:
            self.call_own_methods(path, shape.receiver, node)
        described = library.functions.get(path)
        if path in PLAIN_ASSIGNMENTS:
            return self.assign_plainly(shape, arguments, node)
        special = SPECIAL_FUNCTIONS.get(path)
        if special is not None:
            return special(self, arguments, node)
        if path in MODE_POSITIONS:
            return self.open_file(shape, arguments, node, certainty)
        if described is not None:
            return self.call_described(described, shape, arguments, node, certainty)
        if path in library.classes:
            reference = self.created(node, path)
            self.fill_described(DescribedBase(path), (reference,), arguments)
            is_exception = library.is_subclass(path, BASE_EXCEPTION)
            if not is_exception and path != "builtins.object":
                self.leave_open(
                    OpenReason.OUTSIDE_COMMIT, node, path, may_call_back=False
                )
            return Value(
                frozenset((InstanceShape(DefinitionPlace(path)),)),
                frozenset((reference,)),
                frozenset().union(
                    *(self.sources_within(value) for value in arguments.values)
                ),
            )
        given = [
            *arguments.values,
            *([] if shape.receiver is None else [shape.receiver]),
        ]
        may_call_back = path.partition(".")[0] in RUNNING_ANY_CODE or any(
            map(self.may_lead_back, given)
        )
        if not may_call_back:
            for value in given:
                self.assume(*value.assumptions)
        return self.call_unknown(
            OpenReason.OUTSIDE_COMMIT,
            arguments,
            node,
            path,
            receiver=shape.receiver,
            may_call_back=may_call_back,
        )

    def call_own_methods(self, path: str, receiver: Value, node: ast.AST) -> None:
        used = path.rpartition(".")[2]
        for shape in receiver.ordered_shapes:
            if not isinstance(shape, InstanceShape):
                continue
            order = self.knowledge.classes.lookup_order(shape.class_place)
            names = {
                name
                for base in order
                if isinstance(base, DescribedBase)
                for name in self.knowledge.library.classes[base.path].calls_own
            }
            for name in sorted(names - {used}):
                defining = [
                    base
                    for base in order
                    if isinstance(base, ClassEntry) and name in base.method_names
                ]
                self.call_defined_in(
                    defining[:1], shape, receiver, name, UNKNOWN_ARGUMENTS, node
                )
                self.call_in_subclasses(shape, receiver, name, UNKNOWN_ARGUMENTS, node)

    def call_defined_in(
        self,
        entries: Iterable[ClassEntry],
        shape: InstanceShape,
        value: Value,
        name: str,
        arguments: CallArguments,
        node: ast.AST,
    ) -> None:
        """
        Follow a step that may run a method as classes of the commit define it.

        :param entries: The classes.
        :param shape: What the object it is run on is.
        :param value: That object.
        :param name: The method's name.
        :param arguments: What it is passed.
        :param node: The step.
        """
        for entry in entries:
            with self.perhaps():
                method = self.member_of_entry(entry, shape, value, name, node)
                if method is not None:
                    self.call(
                        method.resting_on(
                            replace(
                                value,
                                assumptions=frozenset(value.certainty.assumptions),
                            )
                        ),
                        arguments,
                        node,
                        name,
                    )

    def call_in_subclasses(
        self,
        shape: InstanceShape,
        value: Value,
        name: str,
        arguments: CallArguments,
        node: ast.AST,
    ) -> None:
        """
        Follow a step that may run a method as subclasses of an object's class define
        it.

        :param shape: What the object is.
        :param value: The object.
        :param name: The method's name.
        :param arguments: What it is passed.
        :param node: The step.
        """
        place = shape.class_place
        if shape.is_exact or place.qualified_name == OBJECT:
            return
        entries = self.knowledge.subclass_choice.overriding(shape, name)
        known = replace(
            value, assumptions=value.assumptions | {Assumption.SUBCLASSES_ARE_KNOWN}
        )
        self.call_defined_in(entries, shape, known, name, arguments, node)

    def call_elsewhere(self, described: LibraryFunction, node: ast.AST) -> None:
        """
        Record the methods of the commit's classes a function of the library may run on
        instances it was not given.

        :param described: The function's description.
        :param node: The step calling it.
        """
        for path in described.calls_elsewhere:
            owner, _, name = path.rpartition(".")
            for unit in self.knowledge.classes.replacing(owner, name):
                self.knowledge.used_as_values.add(unit.key)
                with self.perhaps():
                    self.note_call(
                        CallEdge(unit.key, self.bound_unknown(unit, None, node)),
                        node,
                        Certainty.resting_on((), (OpenReason.OUTSIDE_COMMIT,)),
                    )

    def may_lead_back(self, value: Value) -> bool:
        """
        :param value: Something given to code outside the commit.
        :return: Whether that code may reach the commit's through it.
        """
        return any(self.shape_leads_back(shape) for shape in value.shapes)

    def shape_leads_back(self, shape: Shape) -> bool:
        """
        :param shape: One thing a value may be.
        :return: Whether code outside the commit may reach the commit's through it.
        """
        if isinstance(shape, LibraryShape):
            return False
        if not isinstance(shape, InstanceShape):
            return True
        if shape.class_place.file is not None:
            return not self.is_enumeration(shape.class_place)
        name = shape.class_place.qualified_name
        described = self.knowledge.library.classes.get(name)
        if described is None:
            return False
        if described.held is None or described.is_immutable:
            return False
        return not shape.arguments or any(
            self.shape_leads_back(held)
            for argument in shape.arguments
            for held in argument
        )

    def call_described(
        self,
        described: LibraryFunction,
        shape: LibraryShape,
        arguments: CallArguments,
        node: ast.AST,
        certainty: Certainty,
    ) -> Value:
        """
        Follow the call of a function the library description covers.

        :param described: Its description.
        :param shape: The function.
        :param arguments: What it is passed.
        :param node: The step calling it.
        :param certainty: How certain it is that this function is called.
        :return: What the call gives.
        """
        if self.gives_generator(described, arguments):
            with self.run_when_iterated(node):
                given = self.follow_described(
                    described, shape, arguments, node, certainty
                )
            return self.as_generator(given, node)
        return self.follow_described(described, shape, arguments, node, certainty)

    def gives_generator(
        self, described: LibraryFunction, arguments: CallArguments
    ) -> bool:
        """
        :param described: The description of a function of the library.
        :param arguments: What it is passed.
        :return: Whether it gives an iterator that runs what it was passed.
        """
        return described.returns == "builtins.iterator" and (
            bool(described.calls)
            or any(self.generators_in(value).shapes for value in arguments.values)
        )

    def follow_described(
        self,
        described: LibraryFunction,
        shape: LibraryShape,
        arguments: CallArguments,
        node: ast.AST,
        certainty: Certainty,
    ) -> Value:
        """
        As :meth:`call_described`, whenever what the function does is done.
        """
        self.assume(Assumption.LIBRARY_IS_DESCRIBED)
        sure = certainty.combined_with(
            Certainty.resting_on((Assumption.LIBRARY_IS_DESCRIBED,))
        )

        def selected(names: tuple[str, ...]) -> list[Value]:
            """
            :param names: Arguments as the description names them.
            :return: What they are.
            """
            found: list[Value] = []
            for name in names:
                if name == "receiver":
                    found += [] if shape.receiver is None else [shape.receiver]
                else:
                    found += arguments.named(name)
            return found

        sources = {
            source
            for value in (*arguments.values, *selected(("receiver",)))
            for source in self.sources_within(value)
        }
        for part in described.reads_world:
            source = WorldSource(part)
            sources.add(source)
            self.note(SourceRead(source), node, sure)
        targets = selected(described.writes_to)
        for target in targets:
            self.write_to(
                target,
                described,
                sure,
                node,
                bool(selected(described.flushes_with)),
                target is not arguments.unpacked,
            )
        for part in () if targets else described.changes_world:
            self.note(WorldChange(part), node, sure)
        needed = described.raises_only_with
        may_raise = (
            not needed
            or any(True for name in needed for _given in arguments.named(name))
        ) and not self.is_written_true(described.silenced_by, node)
        for name in described.raises if may_raise else ():
            self.note_possible_raise(self.exception_path(name), node)
        for value in selected(described.advances):
            self.put_deciding(value)
        for value in selected(described.changes):
            self.note_change(value, node, certainty=value.certainty.combined_with(sure))
            for given in () if described.advances else arguments.values:
                self.keep_in_collection(given, node)
                self.put(
                    value.references,
                    None if "dict" in shape.path else ELEMENT,
                    given
                    if not described.iterates
                    else self.element(given).joined(given),
                )
        self.note_undescribed_uses(described, shape, arguments, node)
        self.call_elsewhere(described, node)
        for operator in described.operators:
            for value in selected(operator.arguments):
                caught = (
                    nullcontext()
                    if operator.catches is None
                    else self.ended_by(operator.catches)
                )
                with self.skipped_if(operator.may_be_skipped), caught:
                    self.operate(value, operator.methods, UNKNOWN_ARGUMENTS, node)
        for names in described.element_operators:
            for value in selected(("receiver", "*")):
                self.operate_on_held(value, names, node)
        for value in selected(described.keys):
            self.use_as_key(value, node)
        for value in selected(described.writes):
            with self.perhaps():
                self.operate(value, ("__repr__",), CallArguments(), node)
        iterated = (
            (
                described.iterates,
                ArgumentUse.ITERATE_LATER
                if described.gives_iterator
                else ArgumentUse.ITERATE,
            ),
            (described.collects, ArgumentUse.COLLECT),
            (described.reverses, ArgumentUse.REVERSE),
            (described.spreads, ArgumentUse.SPREAD),
            (described.advances, ArgumentUse.ADVANCE),
        )
        surroundings = (
            self.ended_by("builtins.StopIteration")
            if described.advances and arguments.positional[1:]
            else nullcontext()
        )
        with self.skipped_if(described.may_leave_elements), surroundings:
            items = [
                self.iterate(value, node, use)
                for names, use in iterated
                for value in selected(names)
            ]
        for value in selected(described.spreads):
            self.use_first_as_key(self.element(value), node)
        reached = items or [
            part
            for value in arguments.values
            for part in (value, self.element(value), self.mapped(value, 1))
        ]
        reached += selected(described.starts_from)
        given = CallArguments(
            unpacked=reached[0].joined(*reached[1:]) if reached else None
        )
        answers: list[Value] = []
        for called in selected(described.calls):
            if not self.is_none(called):
                with self.perhaps():
                    answers.append(self.call(called, given, node))
                if described.repeats_with_answer:
                    answers += self.repeated_answers(called, given, answers[-1], node)
                    answers += selected(described.starts_from)
        ordering: list[Value] = []
        for called in selected(described.calls_with_receiver):
            if not self.is_none(called):
                held = self.element(shape.receiver)
                with self.perhaps():
                    ordering.append(self.call(called, CallArguments((held,)), node))
        for value in (*items, *answers, *ordering):
            sources |= self.sources_within(value)
        for value in selected(described.changes) if ordering else ():
            self.put(value.references, None, NOTHING.decided_by(sources))
        if described.always_raises is not None:
            self.note(
                ExceptionRaised(
                    DefinitionPlace(self.exception_path(described.always_raises))
                ),
                node,
                sure,
            )
        if described.always_raises is not None or described.ends_program:
            self.path.is_reached = False
            return NOTHING
        return self.library_result(
            described,
            shape,
            selected,
            arguments,
            node,
            answers if described.gives_answers else items,
        ).decided_by(sources)

    def repeated_answers(
        self, called: Value, given: CallArguments, answer: Value, node: ast.AST
    ) -> list[Value]:
        """
        Follow a function of the library passing a function what it gave before.

        :param called: The function called again and again.
        :param given: What it is passed first.
        :param answer: What it gave then.
        :param node: The step calling the library.
        :return: What it gives after that.
        """
        answers: list[Value] = []
        known = given.unpacked or NOTHING
        while (
            passed := known.joined(answer).nested_up_to(HELD_DEPTH)
        ).shapes != known.shapes or passed.references != known.references:
            known = passed
            with self.perhaps():
                answer = self.call(called, CallArguments(unpacked=known), node)
                answers.append(answer)
        return answers

    def write_to(
        self,
        target: Value,
        described: LibraryFunction,
        certainty: Certainty,
        node: ast.AST,
        may_flush: bool,
        is_given: bool,
    ) -> None:
        """
        Follow a function of the library writing text to its argument.

        :param target: The argument, ``None`` standing for the outside world.
        :param described: The function's description.
        :param certainty: How certain its description is.
        :param node: The step calling it.
        :param may_flush: Whether it may also flush the argument.
        :param is_given: Whether the call surely passes the argument.
        """
        certainty = certainty.combined_with(target.certainty)
        given = replace(target, shapes=target.shapes - {NONE_TYPE})
        if self.is_none(target):
            for part in described.changes_world:
                self.note(WorldChange(part), node, certainty)
            return
        may_be_none = (
            not is_given
            or given.shapes != target.shapes
            or any(isinstance(shape, ArgumentShape) for shape in given.shapes)
        )
        with self.perhaps():
            for part in described.changes_world if may_be_none else ():
                self.note(WorldChange(part), node, certainty)
        self.call_method(given, "write", UNKNOWN_ARGUMENTS, node)
        if may_flush:
            with self.perhaps():
                self.call_method(given, "flush", CallArguments(), node)

    def note_undescribed_uses(
        self,
        described: LibraryFunction,
        shape: LibraryShape,
        arguments: CallArguments,
        node: ast.AST,
    ) -> None:
        """
        Leave a call open that may run operators of the commit's classes in a way the
        description does not tell.

        :param described: The description of the function called.
        :param shape: The function.
        :param arguments: What it is passed.
        :param node: The step.
        """
        followed = described.followed_arguments
        if "*" in followed:
            return
        for name, value in arguments.by_name.items():
            is_followed = name in followed or (
                name.isdigit()
                and not followed.isdisjoint(("only", "several", "positional"))
            )
            if not is_followed and any(map(self.has_operators, value.shapes)):
                self.leave_open(OpenReason.UNDESCRIBED_USE, node, shape.path)

    def has_operators(self, shape: Shape) -> bool:
        """
        :param shape: One thing a value may be.
        :return: Whether it is a class or function of the commit, or an object or a
            collection of objects whose class there has a special method the library may
            run.
        """
        if isinstance(shape, ClassShape | FunctionShape):
            return True
        if not isinstance(shape, InstanceShape):
            return False
        if shape.class_place.file is None:
            return any(
                self.has_operators(held)
                for argument in shape.arguments
                for held in argument
            )
        return any(
            name.startswith("__") and name not in EXPLICIT_METHODS
            for base in self.knowledge.classes.lookup_order(shape.class_place)
            if isinstance(base, ClassEntry)
            for name in base.method_names
        )

    @staticmethod
    def exception_path(name: str) -> str:
        """
        :param name: An exception as the description names it.
        :return: Its dotted path.
        """
        return name if "." in name else f"builtins.{name}"

    @staticmethod
    def is_none(value: Value) -> bool:
        """
        :param value: A value.
        :return: Whether it can only be ``None``.
        """
        return value.shapes == {NONE_TYPE}

    def library_result(
        self,
        described: LibraryFunction,
        shape: LibraryShape,
        selected: Callable[[tuple[str, ...]], list[Value]],
        arguments: CallArguments,
        node: ast.AST,
        items: list[Value],
    ) -> Value:
        """
        :param described: The description of a function called.
        :param shape: The function.
        :param selected: What gives the arguments the description names.
        :param arguments: What it is passed.
        :param node: The step calling it.
        :param items: What the arguments it iterates over gave, or its calls returned.
        :return: What the call gives.
        """
        found = [
            *selected(described.returns_argument),
            *(self.element(one) for one in selected(described.returns_element_of)),
            *(self.mapped(one, 1) for one in selected(described.returns_value_of)),
        ]
        if described.returns_value_of and not arguments.positional[1:]:
            found.append(Value.of(NONE_TYPE))
        held = [
            *(self.element(one) for one in selected(described.keeps_elements_of)),
            *(self.mapped(one, 1) for one in selected(described.keeps_values_of)),
        ]
        shapes: set[Shape] = set()
        if described.returns is not None:
            shapes |= self.knowledge.library.type_shapes(described.returns)
        if described.returns_itself:
            shapes.add(InstanceShape(DefinitionPlace(shape.path)))
        if described.returns_receiver_copy and shape.receiver is not None:
            shapes |= self.copy_by_library(shape.path, shape.receiver, node).shapes
            held.append(self.element(shape.receiver))
        for mapping in selected(described.keeps_items_of):
            pair = [self.mapped(mapping, 0), self.mapped(mapping, 1)]
            held.append(self.tuple_of(pair, node))
        if described.leading_tuple_types is not None:
            leading = [
                Value(self.knowledge.library.type_shapes(name))
                for name in described.leading_tuple_types
            ]
            held.append(self.tuple_of([*leading, *items], node))
        elif described.gives_answers or (
            described.gives_iterator and not described.keeps_elements_of
        ):
            held += items
        is_undescribed = not (shapes or found)
        if is_undescribed:
            shapes.add(UnknownShape(OpenReason.UNKNOWN_CLASS))
        if is_undescribed or described.is_shared:
            found.append(Value(references=frozenset((UNDECIDED_OBJECT,))))
        if shapes:
            found.append(
                self.made_by_library(
                    frozenset(shapes),
                    held,
                    [*arguments.values, *selected(("receiver",))],
                    node,
                    shape.path,
                )
            )
        return replace(
            found[0].joined(*found[1:]),
            assumptions=frozenset().union(*(one.assumptions for one in found))
            | {Assumption.LIBRARY_IS_DESCRIBED},
        )

    def is_written_true(self, names: tuple[str, ...], node: ast.AST) -> bool:
        """
        :param names: Arguments as :class:`.library.LibraryFunction` names them.
        :param node: The step calling a function.
        :return: Whether the step passes ``True`` for one of them, written as such.
        """
        if self.through is not None or not isinstance(node, ast.Call):
            return False
        has_unpacked = any(isinstance(one, ast.Starred) for one in node.args)
        written = {
            **{str(number): one for number, one in enumerate(node.args)},
            **{keyword.arg: keyword.value for keyword in node.keywords},
        }
        return not has_unpacked and any(
            isinstance(one, ast.Constant) and one.value is True
            for one in map(written.get, names)
        )

    def made_by_library(
        self,
        shapes: Shapes,
        held: list[Value],
        given: list[Value],
        node: ast.AST,
        path: str,
    ) -> Value:
        """
        :param shapes: What a function of the library makes.
        :param held: What its description says the result holds.
        :param given: Everything the function got.
        :param node: The step calling it.
        :param path: The function's dotted path.
        :return: The result.
        """
        if all(self.is_immutable(shape) for shape in shapes):
            return Value(shapes)
        reference = self.created(node, path)
        if any(
            isinstance(shape, InstanceShape) and shape.arguments for shape in shapes
        ):
            held = [replace(value, shapes=frozenset()) for value in held]
        content = held[0].joined(*held[1:]) if held else NOTHING
        if content.shapes:
            shapes = frozenset(
                replace(shape, arguments=(content.shapes,))
                if isinstance(shape, InstanceShape) and not shape.arguments
                else shape
                for shape in shapes
            )
        for value in held:
            self.put((reference,), ELEMENT, value)
        for value in given if not held else ():
            inside = self.reached_through(value.references)
            self.put(
                (reference,),
                ELEMENT,
                Value(
                    references=value.references | inside,
                    sources=value.sources,
                    assumptions=value.assumptions,
                ),
            )
        return Value(
            shapes,
            frozenset((reference,)),
            assumptions=frozenset().union(*(value.assumptions for value in held)),
        )

    def mapped(self, value: Value, position: int) -> Value:
        """
        :param value: A mapping.
        :param position: Zero for its keys, one for its values.
        :return: What one of them is.
        """
        shapes: set[Shape] = set()
        for shape in value.ordered_shapes:
            known = isinstance(shape, InstanceShape) and len(shape.arguments) > position
            shapes |= (
                shape.arguments[position]
                if known
                else {UnknownShape(OpenReason.UNKNOWN_CLASS)}
            )
        return self.held_value(value, ELEMENT, frozenset(shapes))

    # %%% functions with a meaning of their own

    def open_file(
        self,
        shape: LibraryShape,
        arguments: CallArguments,
        node: ast.AST,
        certainty: Certainty,
    ) -> Value:
        """
        Follow the opening of a file, which changes it only in some modes.

        :param shape: The function opening it.
        :param arguments: What it is passed.
        :param node: The step calling it.
        :param certainty: How certain it is that this function is called.
        :return: The file.
        """
        position = MODE_POSITIONS[shape.path]
        described = self.knowledge.library.functions[shape.path]
        is_given = (
            len(arguments.positional) > position
            or "mode" in arguments.keywords
            or arguments.unpacked is not None
        )
        mode = self.constant_argument(node, position)
        if mode is None and isinstance(node, ast.Call):
            for keyword in node.keywords:
                if keyword.arg == "mode" and isinstance(keyword.value, ast.Constant):
                    mode = str(keyword.value.value)
        opened = self.call_described(described, shape, arguments, node, certainty)
        if not is_given or (mode is not None and READING_MODES.issuperset(mode)):
            return opened
        self.note(
            WorldChange(WorldPart.FILES),
            node,
            certainty.combined_with(
                Certainty.resting_on(
                    (Assumption.LIBRARY_IS_DESCRIBED,),
                    (OpenReason.DEPENDS_ON_VALUE,) if mode is None else (),
                )
            ),
        )
        return replace(
            opened,
            shapes=frozenset((InstanceShape(DefinitionPlace("builtins.text_file")),)),
        )

    def read_attribute_by_name(self, arguments: CallArguments, node: ast.AST) -> Value:
        """
        Follow a call of :func:`getattr`.

        :param arguments: What it is passed.
        :param node: The step calling it.
        :return: What the attribute holds.
        """
        name = self.constant_argument(node, 1)
        if not arguments.positional or name is None:
            self.leave_open(OpenReason.COMPUTED, node)
            return Value.unknown(
                OpenReason.COMPUTED,
                frozenset().union(*(value.sources for value in arguments.values)),
            )
        if len(arguments.positional) < 3:
            return self.attribute(arguments.positional[0], name, node)
        with self.ended_by("builtins.AttributeError"):
            found = self.attribute(arguments.positional[0], name, node)
        return found.joined(*arguments.positional[2:])

    def look_for_attribute(self, arguments: CallArguments, node: ast.AST) -> Value:
        """
        Follow a call of :func:`hasattr`, which runs a property of that name.

        :param arguments: What it is passed.
        :param node: The step calling it.
        :return: Whether the attribute is there.
        """
        name = self.constant_argument(node, 1)
        if name is None:
            self.assume(Assumption.OPERATIONS_ARE_PLAIN)
        elif arguments.positional:
            with self.ended_by("builtins.AttributeError"):
                self.attribute(arguments.positional[0], name, node)
        return Value(
            frozenset((InstanceShape(DefinitionPlace("builtins.bool")),)),
            sources=frozenset().union(*(value.sources for value in arguments.values)),
        )

    @staticmethod
    def constant_argument(node: ast.AST, position: int) -> str | None:
        """
        :param node: A call.
        :param position: The position of an argument.
        :return: The string written there, ``None`` when it is none.
        """
        if not isinstance(node, ast.Call) or len(node.args) <= position:
            return None
        written = node.args[position]
        is_text = isinstance(written, ast.Constant) and isinstance(written.value, str)
        return written.value if is_text else None

    def assign_attribute_by_name(
        self, arguments: CallArguments, node: ast.AST
    ) -> Value:
        """
        Follow a call of :func:`setattr` or :func:`delattr`.

        :param arguments: What it is passed.
        :param node: The step calling it.
        :return:``None``.
        """
        name = self.constant_argument(node, 1)
        if not arguments.positional:
            self.leave_open(OpenReason.COMPUTED, node)
            return Value.of(NONE_TYPE)
        holder = arguments.positional[0]
        value = NOTHING.joined(*arguments.positional[2:])
        if name is None:
            self.leave_open(OpenReason.COMPUTED, node)
            self.note_change(holder, node)
            self.put(holder.references, None, value)
        else:
            self.assign_attribute(holder, name, value, node)
        return Value.of(NONE_TYPE)

    def assign_plainly(
        self, shape: LibraryShape, arguments: CallArguments, node: ast.AST
    ) -> Value:
        """
        Follow a call of :meth:`object.__setattr__` or :meth:`object.__delattr__`, which
        runs no method of the same name an instance has.

        :param shape: The method.
        :param arguments: What it is passed.
        :param node: The step calling it.
        :return:``None``.
        """
        is_bound = shape.receiver is not None
        name = self.constant_argument(node, 0 if is_bound else 1)
        given = [*([shape.receiver] if is_bound else ()), *arguments.positional]
        if not given:
            self.leave_open(OpenReason.COMPUTED, node)
        elif name is None:
            self.leave_open(OpenReason.COMPUTED, node)
            self.note_change(given[0], node)
            self.put(given[0].references, None, NOTHING.joined(*given[2:]))
        else:
            self.assign_attribute(
                given[0], name, NOTHING.joined(*given[2:]), node, runs_hooks=False
            )
        return Value.of(NONE_TYPE)

    def make_plain_instance(self, arguments: CallArguments, node: ast.AST) -> Value:
        """
        Follow a call of the ``__new__`` of a class of the library that only makes the
        instance.

        :param arguments: What it is passed, first the class of the instance.
        :param node: The step calling it.
        :return: The instance.
        """
        if len(arguments.values) > 1:
            self.assume(Assumption.OPERATIONS_ARE_PLAIN)
        if not arguments.positional:
            return Value.unknown(OpenReason.UNKNOWN_CLASS)
        value = arguments.positional[0]
        return Value(
            frozenset(
                InstanceShape(shape.class_place, is_exact=shape.is_exact)
                if isinstance(shape, ClassShape)
                else UnknownShape(OpenReason.UNKNOWN_CLASS)
                for shape in value.shapes
            ),
            frozenset((self.created(node, "instance"),)),
            frozenset().union(*(self.sources_within(one) for one in arguments.values)),
            value.assumptions,
            value.reasons,
        )

    def class_of_argument(self, arguments: CallArguments, node: ast.AST) -> Value:
        """
        Follow a call of :class:`type`.

        :param arguments: What it is passed.
        :param node: The step calling it.
        :return: The class.
        """
        if len(arguments.positional) != 1:
            self.leave_open(OpenReason.GENERATED_CODE, node)
            return Value.unknown(OpenReason.GENERATED_CODE)
        value = arguments.positional[0]
        return Value(
            frozenset(
                ClassShape(shape.class_place, shape.is_exact)
                if isinstance(shape, InstanceShape)
                else UnknownShape(OpenReason.UNKNOWN_CLASS)
                for shape in value.shapes
            ),
            frozenset((UNDECIDED_OBJECT,)),
            value.sources,
            value.assumptions,
        )

    def run_computed_code(self, arguments: CallArguments, node: ast.AST) -> Value:
        """
        Follow a call running code no source shows.

        :param arguments: What it is passed.
        :param node: The step calling it.
        :return: What it gives.
        """
        return self.call_unknown(OpenReason.COMPUTED, arguments, node)

    def enter_argument(self, arguments: CallArguments, node: ast.AST) -> Value:
        """
        Follow a call entering a context manager that something leaves later.

        :param arguments: What it is passed.
        :param node: The step calling it.
        :return: What the context manager gives.
        """
        entered = NOTHING.joined(*arguments.values)
        given, _may_discard = self.enter(entered, node)
        return given

    def make_iterator(self, arguments: CallArguments, node: ast.AST) -> Value:
        """
        Follow a call of :func:`iter`, which given two arguments calls the first until
        it gives the second.

        :param arguments: What it is passed.
        :param node: The step calling it.
        :return: The iterator.
        """
        if arguments.unpacked is not None:
            return self.run_computed_code(arguments, node)
        if len(arguments.positional) == 1:
            path = "builtins.iter"
            described = self.knowledge.library.functions[path]
            return self.call_described(
                described, LibraryShape(path), arguments, node, PROVED
            )
        called, *awaited = arguments.values
        with self.perhaps():
            answer = self.call(called, CallArguments(), node)
            for value in awaited:
                self.operate(answer, ("__eq__",), CallArguments((value,)), node)
        return Value.unknown(OpenReason.COMPUTED, answer.sources)

    def make_partial(self, arguments: CallArguments, node: ast.AST) -> Value:
        """
        Follow a call of :func:`functools.partial`.

        :param arguments: What it is passed.
        :param node: The step calling it.
        :return: What it gives, which calls the function when called.
        """
        for value in arguments.values:
            self.note_handed_over(value, node)
        return Value.unknown(
            OpenReason.COMPUTED,
            frozenset().union(*(value.sources for value in arguments.values)),
        )

    # %%% code run without a call

    def operate(
        self,
        value: Value,
        names: tuple[str, ...],
        arguments: CallArguments,
        node: ast.AST,
    ) -> Value | None:
        """
        Follow the special method an operator runs.

        :param value: The operand whose class may define it.
        :param names: The method, then those tried when the class does not have it.
        :param arguments: What it is passed.
        :param node: The step applying the operator.
        :return: What the commit's or library's code for it gives, ``None`` when none is
            seen to run.
        """
        self.assume(*value.assumptions)
        surroundings = (
            self.ended_by("builtins.TypeError")
            if names == LENGTH_METHODS
            else nullcontext()
        )
        with surroundings:
            given = [
                self.operate_on(shape, value, names, arguments, node)
                for shape in self.each_way(value.ordered_shapes)
            ]
        found = [one for one in given if one is not None]
        return found[0].joined(*found[1:]) if found else None

    def operate_on(
        self,
        shape: Shape,
        value: Value,
        names: tuple[str, ...],
        arguments: CallArguments,
        node: ast.AST,
    ) -> Value | None:
        """
        As :meth:`operate`.

        :param shape: One thing the operand may be.
        """
        if isinstance(shape, ArgumentShape):
            self.assume(Assumption.OPERATIONS_ARE_PLAIN)
            self.defer(shape, value, ArgumentUse.OPERATOR, node, names)
            return None
        if names[-1] == "__iter__" and not isinstance(shape, InstanceShape):
            return self.iterate_shape(shape, value, node, ArgumentUse.ITERATE)
        if isinstance(shape, UnknownShape) or self.is_open(shape):
            self.assume(Assumption.OPERATIONS_ARE_PLAIN)
            return None
        if isinstance(shape, ClassShape):
            if names[0] == SUBCLASS_HOOK:
                self.ask_subclass_hooks(shape, node)
                return None
            return self.operate(
                self.as_instance_of_metaclass(shape, value), names, arguments, node
            )
        if not isinstance(shape, InstanceShape):
            return None
        running = names[:1] if names[0] == "__ne__" else names
        if names[0] in HELD_OPERATIONS and self.is_handled_by_collection(
            shape, running
        ):
            for name in HELD_OPERATIONS[names[0]]:
                self.operate_on_held(self.instance(shape, value), (name,), node)
        if self.is_exception(shape) and names[-1] == "__repr__":
            self.write_exception(self.instance(shape, value), names, node)
        special = tuple(name for name in names if name != "__iter__")
        self.defer(shape, value, ArgumentUse.OPERATOR, node, special)
        self.operate_on_subclasses(shape, value, special, arguments, node)
        method = self.special_method(shape, value, special, node)
        if method is None:
            if names[-1] != "__iter__":
                return None
            if len(names) > 1:
                with self.perhaps():
                    self.operate(
                        self.instance(shape, value), LENGTH_METHODS, arguments, node
                    )
            return self.iterate_shape(shape, value, node, ArgumentUse.ITERATE)
        if self.is_effectless(method):
            return self.described_result(method, node)
        return self.call(
            method.resting_on(
                replace(value, assumptions=frozenset(value.certainty.assumptions))
            ),
            arguments,
            node,
            names[0],
        )

    def ask_subclass_hooks(self, shape: ClassShape, node: ast.AST) -> None:
        """
        Follow a class and its subclasses being asked what is a subclass of them.

        :param shape: The class.
        :param node: The step asking.
        """
        for entry in self.knowledge.classes.related(shape.class_place):
            if SUBCLASS_HOOK in entry.functions:
                with self.perhaps():
                    self.call_method(
                        Value.of(ClassShape(entry.place)),
                        SUBCLASS_HOOK,
                        UNKNOWN_ARGUMENTS,
                        node,
                    )

    def operate_on_subclasses(
        self,
        shape: InstanceShape,
        value: Value,
        names: tuple[str, ...],
        arguments: CallArguments,
        node: ast.AST,
    ) -> None:
        """
        Follow the special methods only subclasses of an operand's class define.

        :param shape: What the operand is.
        :param value: The operand.
        :param names: As :meth:`operate`.
        :param arguments: What the method is passed.
        :param node: The step applying the operator.
        """
        for name in names:
            if self.has_method(shape, name):
                return
            self.call_in_subclasses(shape, value, name, arguments, node)

    def is_handled_by_collection(
        self, shape: InstanceShape, names: tuple[str, ...]
    ) -> bool:
        """
        :param shape: What an object is.
        :param names: Methods, as :meth:`operate`.
        :return: Whether they are those of a collection of the library, whose own code
            compares, looks for and writes what the object holds.
        """
        if shape.class_place.qualified_name in WORLD_CLASSES:
            return False
        for base in self.knowledge.classes.lookup_order(shape.class_place):
            if isinstance(base, ClassEntry) and base.method_names.intersection(names):
                return False
            if (
                isinstance(base, DescribedBase)
                and self.knowledge.library.classes[base.path].held is not None
            ):
                return shape.class_place.file is None or not base.path.startswith(
                    ABSTRACT_COLLECTIONS
                )
        return False

    def is_exception(self, shape: InstanceShape) -> bool:
        """
        :param shape: What an object is.
        :return: Whether it is an exception of the library.
        """
        return self.knowledge.classes.is_subclass(
            shape.class_place, DefinitionPlace(BASE_EXCEPTION)
        ) and not self.has_method(shape, "__str__")

    def write_exception(
        self, value: Value, names: tuple[str, ...], node: ast.AST
    ) -> None:
        """
        Follow the writing of an exception, which writes what it was made with.

        :param value: The exception.
        :param names: The methods writing it, each instead of those after it.
        :param node: The step.
        """
        self.assume(Assumption.OPERATIONS_ARE_PLAIN)
        kept = [self.held_in(one, None) for one in value.references]
        for given in kept:
            with self.perhaps():
                self.operate(given, names, UNKNOWN_ARGUMENTS, node)

    def is_effectless(self, method: Value) -> bool:
        """
        :param method: A method an operator runs.
        :return: Whether it is one of the library's that only computes its result.
        """
        shape = next(iter(method.shapes))
        described = (
            self.knowledge.library.functions.get(shape.path)
            if isinstance(shape, LibraryShape)
            else None
        )
        return (
            described is not None
            and described.only_computes
            and shape.receiver is not None
        )

    def described_result(self, method: Value, node: ast.AST) -> Value:
        """
        :param method: A method of the library that only computes its result.
        :param node: The step running it.
        :return: That result.
        """
        shape = next(iter(method.shapes))
        self.assume(Assumption.LIBRARY_IS_DESCRIBED)
        described = self.knowledge.library.functions[shape.path]
        if described.returns_receiver_copy:
            return self.copy_by_library(shape.path, shape.receiver, node)
        return Value(
            self.knowledge.library.type_shapes(described.returns),
            sources=self.sources_within(shape.receiver),
        ).resting_on(shape.receiver)

    def use_as_key(self, value: Value, node: ast.AST) -> None:
        """
        Follow what a dictionary or set runs to find something.

        :param value: What it looks for or adds.
        :param node: The step.
        """
        self.operate(value, ("__hash__",), CallArguments(), node)
        with self.perhaps():
            self.operate(value, ("__eq__",), UNKNOWN_ARGUMENTS, node)

    def use_first_as_key(self, pair: Value, node: ast.AST) -> None:
        """
        Follow what a dictionary does to find the key of a pair put into it.

        :param pair: The key and its value.
        :param node: The step.
        """
        for shape in pair.ordered_shapes:
            is_pair = isinstance(shape, InstanceShape) and len(shape.arguments) > 1
            with self.perhaps():
                self.use_as_key(
                    self.held_value(pair, ELEMENT, shape.arguments[0])
                    if is_pair
                    else self.iterate(
                        self.instance(shape, pair), node, ArgumentUse.COLLECT
                    ),
                    node,
                )

    def operate_on_held(
        self, value: Value, names: tuple[str, ...], node: ast.AST
    ) -> None:
        """
        Follow an operation a collection carries out on what it holds.

        :param value: The collection.
        :param names: As :meth:`operate`.
        :param node: The step.
        """
        self.assume(Assumption.OPERATIONS_ARE_PLAIN)
        shapes = frozenset(
            held
            for shape in value.shapes
            if isinstance(shape, InstanceShape)
            for argument in shape.arguments
            for held in argument
        )
        with self.perhaps():
            self.operate(
                Value(
                    shapes,
                    self.reached_through(value.references),
                    assumptions=value.assumptions,
                    reasons=value.reasons,
                ),
                names,
                UNKNOWN_ARGUMENTS,
                node,
            )

    def special_method(
        self,
        shape: InstanceShape,
        value: Value,
        names: tuple[str, ...],
        node: ast.AST,
    ) -> Value | None:
        """
        :param shape: What an operand is.
        :param value: The operand.
        :param names: As :meth:`operate`.
        :param node: The step applying the operator.
        :return: The method the commit or the library description has for it.
        """
        assumed: set[Assumption] = set()
        for name in names:
            for base in self.knowledge.classes.lookup_order(shape.class_place):
                if isinstance(base, UndecidedBase):
                    assumed.add(Assumption.OPERATIONS_ARE_PLAIN)
                    self.assume(*assumed)
                    break
                is_defined = (
                    name in base.method_names
                    if isinstance(base, ClassEntry)
                    else f"{base.path}.{name}" in self.knowledge.library.functions
                    and base.path != OBJECT
                )
                if (
                    isinstance(base, DescribedBase)
                    and not is_defined
                    and self.knowledge.library.defines(base.path, name)
                ):
                    break
                if (
                    isinstance(base, ClassEntry)
                    and base.is_dataclass
                    and name in GENERATED_METHODS
                    and not is_defined
                ):
                    self.assume(Assumption.OPERATIONS_ARE_PLAIN)
                if (
                    isinstance(base, ClassEntry)
                    and base.has_generated_order
                    and name in ORDER_METHODS
                    and not is_defined
                ):
                    self.assume(Assumption.LIBRARY_IS_DESCRIBED)
                    with self.perhaps():
                        self.operate(
                            self.instance(shape, value),
                            ("__eq__",),
                            UNKNOWN_ARGUMENTS,
                            node,
                        )
                    written = [one for one in ORDER_METHODS if one in base.functions]
                    if not written:
                        return None
                    found = self.member(
                        shape, self.instance(shape, value), written[0], node
                    )
                    return found and found.resting_on(value)
                if is_defined:
                    found = self.member(
                        replace(shape, is_exact=True)
                        if shape.class_place.file is None
                        else shape,
                        self.instance(shape, value),
                        name,
                        node,
                    )
                    return found and replace(
                        found.resting_on(value),
                        assumptions=found.assumptions | value.assumptions | assumed,
                    )
        return None

    def iterate(
        self, value: Value, node: ast.AST, use: ArgumentUse = ArgumentUse.ITERATE
    ) -> Value:
        """
        Follow an iteration.

        :param value: What is iterated over.
        :param node: The step iterating over it.
        :param use: Whether it is iterated over or only asked for its next element.
        :return: What it gives.
        """
        self.assume(*value.assumptions)
        found = [
            self.iterate_shape(shape, value, node, use)
            for shape in self.each_way(
                list(self.exact_shapes(value)) or value.ordered_shapes
            )
        ]
        return found[0].joined(*found[1:]) if found else NOTHING

    def iterate_shape(
        self, shape: Shape, value: Value, node: ast.AST, use: ArgumentUse
    ) -> Value:
        """
        As :meth:`iterate`.

        :param shape: One thing that is iterated over.
        """
        if isinstance(shape, SuspendedShape):
            with self.skipped_if(
                use in (ArgumentUse.ITERATE_LATER, ArgumentUse.ADVANCE)
            ):
                given = self.resume(shape, value, node, gives_elements=True)
            return given
        if isinstance(shape, ClassShape):
            made = self.as_instance_of_metaclass(shape, value)
            if made.shapes:
                return self.iterate(made, node, use)
        if isinstance(shape, ArgumentShape):
            self.defer(shape, value, use, node)
        if isinstance(shape, (ArgumentShape, UnknownShape)) or self.is_open(shape):
            self.assume(Assumption.OPERATIONS_ARE_PLAIN)
        if isinstance(shape, InstanceShape) and (
            shape.class_place in self.knowledge.classes.entries
            or shape.class_place.qualified_name in WORLD_CLASSES
        ):
            given = (
                self.operate(
                    self.instance(shape, value),
                    ("__next__", "__anext__"),
                    CallArguments(),
                    node,
                )
                if use is ArgumentUse.ADVANCE
                else self.iterate_instance(shape, value, node, use)
            )
            if given is not None:
                return given
        if isinstance(shape, InstanceShape) and shape.class_place == GENERATOR:
            self.leave_generator_open(value, node)
        if self.is_abstract_collection(shape):
            self.assume(Assumption.OPERATIONS_ARE_PLAIN)
            self.defer(shape, value, use, node)
            for name in self.arguments_in(value):
                self.deferred.setdefault(
                    DeferredUse(name, use, guards=self.guards_of_use), node
                )
        return self.element(replace(value, shapes=frozenset((shape,))))

    def leave_generator_open(self, value: Value, node: ast.AST) -> None:
        """
        Record that a generator expression or ``map`` of another unit runs here.

        :param value: What is iterated over.
        :param node: The step doing so.
        """
        is_from_here = value.references and all(
            isinstance(reference.origin, CreatedOrigin)
            for reference in value.references
        )
        if not is_from_here:
            self.leave_open(OpenReason.RUN_WHEN_ITERATED, node)

    @staticmethod
    def is_abstract_collection(shape: Shape) -> bool:
        """
        :param shape: What an object is annotated as.
        :return: Whether its class says nothing of the code giving its elements.
        """
        return isinstance(
            shape, InstanceShape
        ) and shape.class_place.qualified_name.startswith("collections.abc.")

    def iterate_instance(
        self, shape: InstanceShape, value: Value, node: ast.AST, use: ArgumentUse
    ) -> Value | None:
        """
        :param shape: What an object is.
        :param value: The object.
        :param node: The step iterating over it.
        :param use: How it is iterated over.
        :return: What its own code gives, ``None`` when it has none.
        """
        step = (self.unit.key, f"{use} {shape.class_place.qualified_name}")
        if step in self.pending:
            return None
        self.pending.add(step)
        if use is ArgumentUse.SPREAD and self.is_copied_at_once(shape):
            self.pending.discard(step)
            return self.element(self.instance(shape, value))
        if use is ArgumentUse.SPREAD and self.has_method(shape, "keys"):
            given = self.read_items(shape, value, node)
            self.pending.discard(step)
            return given
        given = None
        names = (
            ("__reversed__",)
            if use is ArgumentUse.REVERSE
            else ("__aiter__",)
            if use is ArgumentUse.ITERATE_ASYNCHRONOUSLY
            else ("__iter__",)
        )
        method = self.special_method(shape, value, names, node)
        if method is not None:
            iterator = self.call(method, CallArguments(), node)
            with self.skipped_if(
                use in (ArgumentUse.ITERATE_LATER, ArgumentUse.REVERSE)
            ):
                given = self.elements_given(iterator, node, use)
        else:
            by_position = self.special_method(shape, value, ("__getitem__",), node)
            if by_position is not None and shape.class_place.file is not None:
                is_later = use in (ArgumentUse.ITERATE_LATER, ArgumentUse.REVERSE)
                if use is not ArgumentUse.ITERATE:
                    with self.skipped_if(use is ArgumentUse.ITERATE_LATER):
                        self.operate(value, ("__len__",), CallArguments(), node)
                with (
                    self.skipped_if(is_later),
                    self.ended_by("builtins.IndexError"),
                ):
                    given = self.call(by_position, UNKNOWN_ARGUMENTS, node)
        self.pending.discard(step)
        return given

    def elements_given(self, iterator: Value, node: ast.AST, use: ArgumentUse) -> Value:
        """
        :param iterator: What an object's own code gives to be iterated over.
        :param node: The step iterating over it.
        :param use: How it is iterated over.
        :return: What the iterator gives.
        """
        if use is ArgumentUse.ITERATE_ASYNCHRONOUSLY:
            with self.ended_by("builtins.StopAsyncIteration"):
                following = self.operate(
                    iterator, ("__anext__",), CallArguments(), node
                )
                if following is not None:
                    return self.wait_for(following, node)
            return self.iterate(iterator, node, use)
        with self.ended_by("builtins.StopIteration"):
            following = self.operate(iterator, ("__next__",), CallArguments(), node)
        return self.iterate(iterator, node) if following is None else following

    @contextmanager
    def ended_by(self, class_path: str) -> Iterator[None]:
        """
        Read code that Python runs until it raises an exception of some class.

        :param class_path: That class, whose exceptions Python then discards.
        """
        reached = self.path.is_reached
        with self.within(catching(class_path)):
            yield
        self.path.is_reached = reached

    def is_copied_at_once(self, shape: InstanceShape) -> bool:
        """
        :param shape: What an object is.
        :return: Whether it is a dictionary whose class leaves iterating over it to
            Python, which then copies it without running code of the class.
        """
        order = self.knowledge.classes.lookup_order(shape.class_place)
        return DescribedBase("builtins.dict") in order and not any(
            isinstance(base, ClassEntry) and "__iter__" in base.method_names
            for base in order
        )

    def has_method(self, shape: InstanceShape, name: str) -> bool:
        """
        :param shape: What an object is.
        :param name: The name of a method.
        :return: Whether its class or one of its bases defines it.
        """
        return any(
            name in base.method_names
            if isinstance(base, ClassEntry)
            else not isinstance(base, UndecidedBase)
            and f"{base.path}.{name}" in self.knowledge.library.functions
            and base.path != OBJECT
            for base in self.knowledge.classes.lookup_order(shape.class_place)
        )

    def read_items(self, shape: InstanceShape, value: Value, node: ast.AST) -> Value:
        """
        Follow the reading of every key and value of an object with ``keys``.

        :param shape: What the object is.
        :param value: The object.
        :param node: The step.
        :return: Its keys and values.
        """
        one = self.instance(shape, value)
        keys = self.call_method(one, "keys", CallArguments(), node)
        self.iterate(keys, node)
        with self.perhaps():
            values = self.operate(one, ("__getitem__",), UNKNOWN_ARGUMENTS, node)
        return keys if values is None else keys.joined(values)

    def resume(
        self,
        shape: SuspendedShape,
        value: Value,
        node: ast.AST,
        gives_elements: bool,
    ) -> Value:
        """
        Follow the running of code a call only prepared.

        :param shape: The code.
        :param value: What the call gave.
        :param node: The step running it.
        :param gives_elements: Whether what it yields is asked for.
        :return: What it gives.
        """
        unit = self.knowledge.units[shape.unit]
        arguments = self.suspended.get(shape.site)
        passed = (
            self.bound(unit, None, UNKNOWN_ARGUMENTS, node)
            if arguments is None
            else dict(arguments)
        )
        certainty = value.certainty
        if arguments is None:
            self.assume(Assumption.OPERATIONS_ARE_PLAIN)
        return self.run(unit, passed, node, certainty, gives_elements)

    def enter(
        self, value: Value, node: ast.AST, is_asynchronous: bool = False
    ) -> tuple[Value, bool]:
        """
        Follow a ``with`` statement running code around its block.

        :param value: The context manager.
        :param node: The step using it.
        :param is_asynchronous: Whether the statement awaits it.
        :return: What it gives the block, and whether it may discard an exception.
        """
        self.assume(*value.assumptions)
        found: list[Value] = []
        may_discard = False
        for shape in self.each_way(
            list(self.exact_shapes(value)) or value.ordered_shapes
        ):
            manager = self.instance(shape, value)
            is_reached = self.path.is_reached
            if isinstance(shape, SuspendedShape):
                found.append(self.resume(shape, value, node, gives_elements=True))
                may_discard |= self.catches_at_yield(shape.unit)
                self.path.is_reached = is_reached
                continue
            if isinstance(shape, ArgumentShape):
                self.defer(
                    shape,
                    value,
                    ArgumentUse.ENTER_ASYNCHRONOUSLY
                    if is_asynchronous
                    else ArgumentUse.ENTER,
                    node,
                )
            entering, leaving = (
                self.manager_method(shape, manager, name, node)
                for name in (
                    ("__aenter__", "__aexit__")
                    if is_asynchronous
                    else ("__enter__", "__exit__")
                )
            )
            if entering is None or leaving is None:
                found.append(
                    self.call_unknown(
                        OpenReason.UNKNOWN_CLASS,
                        CallArguments(),
                        node,
                        "__enter__",
                        shape.name if isinstance(shape, ArgumentShape) else None,
                        manager,
                    )
                )
                may_discard = True
                continue
            entered = self.call(entering, CallArguments(), node, "__enter__")
            is_reached = self.path.is_reached
            result = self.call(leaving, UNKNOWN_ARGUMENTS, node, "__exit__")
            if is_asynchronous:
                result = self.wait_for(result, node)
                self.path.is_reached = is_reached
                entered = self.wait_for(entered, node)
            else:
                self.path.is_reached = is_reached
            found.append(entered)
            may_discard |= not self.is_none(result) and bool(result.shapes)
        return (found[0].joined(*found[1:]) if found else NOTHING), may_discard

    def manager_method(
        self, shape: Shape, manager: Value, name: str, node: ast.AST
    ) -> Value | None:
        """
        :param shape: What a context manager is.
        :param manager: The context manager.
        :param name: The method's name.
        :param node: The step using it.
        :return: That method, ``None`` when it is unknown.
        """
        if not isinstance(shape, InstanceShape):
            return None
        method = self.attribute_of(shape, manager, name, node)
        if method is None or not method.shapes:
            return None
        return method.resting_on(manager)

    def catches_at_yield(self, key: UnitKey) -> bool:
        """
        :param key: A generator function.
        :return: Whether it may keep an exception thrown in where it yields.
        """
        summary = self.summary_of(self.knowledge.units[key])
        return summary is not None and summary.may_catch_at_yield

    def wait_for(self, value: Value, node: ast.AST) -> Value:
        """
        Follow an ``await``.

        :param value: What is awaited.
        :param node: The step awaiting it.
        :return: What it gives.
        """
        found: list[Value] = []
        for shape in self.each_way(value.ordered_shapes):
            if isinstance(shape, SuspendedShape):
                found.append(self.resume(shape, value, node, gives_elements=False))
                continue
            argument = shape.name if isinstance(shape, ArgumentShape) else None
            if argument is not None:
                self.defer(shape, value, ArgumentUse.AWAIT, node)
            found.append(
                self.call_unknown(
                    OpenReason.UNKNOWN_CLASS,
                    CallArguments(),
                    node,
                    "__await__",
                    argument,
                    value,
                )
            )
        return found[0].joined(*found[1:]) if found else NOTHING

    def change_in_place(self, value: Value, name: str, node: ast.AST) -> Value | None:
        """
        Follow what an augmented assignment does to the object a name held.

        :param value: The object.
        :param name: The operator's method.
        :param node: The assignment.
        :return: What the commit's code for it gives, ``None`` when none is seen to run.
        """
        self.assume(*value.assumptions)
        given = None
        for shape in self.each_way(value.ordered_shapes):
            one = self.instance(shape, value)
            if isinstance(shape, (ArgumentShape, UnknownShape)) or self.is_open(shape):
                if isinstance(shape, ArgumentShape):
                    self.defer(shape, value, ArgumentUse.CHANGE_IN_PLACE, node, (name,))
                self.assume(Assumption.OPERATIONS_ARE_PLAIN)
                if self.through is None:
                    self.note_change(
                        one,
                        node,
                        certainty=Certainty.resting_on((), (OpenReason.UNKNOWN_CLASS,)),
                    )
                continue
            if not isinstance(shape, InstanceShape):
                continue
            if shape.class_place in self.knowledge.classes.entries:
                given = self.operate(one, (name,), UNKNOWN_ARGUMENTS, node)
            path = shape.class_place.qualified_name
            is_mutable = any(
                self.knowledge.classes.is_subclass(
                    shape.class_place, DefinitionPlace(base)
                )
                for base in (
                    "collections.abc.MutableSequence",
                    "collections.abc.MutableMapping",
                    "collections.abc.MutableSet",
                )
            )
            if is_mutable or path == "collections.Counter":
                self.note_change(one, node)
        return given


USES = MappingProxyType(
    {
        ArgumentUse.CALL: CallReading.use_by_calling,
        ArgumentUse.METHOD: CallReading.use_method,
        ArgumentUse.OPERATOR: CallReading.use_operator,
        ArgumentUse.ATTRIBUTE: CallReading.use_attribute,
        ArgumentUse.ITERATE: CallReading.use_by_iterating,
        ArgumentUse.ADVANCE: CallReading.use_by_iterating,
        ArgumentUse.COLLECT: CallReading.use_by_iterating,
        ArgumentUse.ITERATE_LATER: CallReading.use_by_iterating,
        ArgumentUse.REVERSE: CallReading.use_by_iterating,
        ArgumentUse.SPREAD: CallReading.use_by_iterating,
        ArgumentUse.ENTER: CallReading.use_by_entering,
        ArgumentUse.ENTER_ASYNCHRONOUSLY: CallReading.use_by_entering_asynchronously,
        ArgumentUse.ITERATE_ASYNCHRONOUSLY: CallReading.use_by_iterating,
        ArgumentUse.AWAIT: CallReading.use_by_awaiting,
        ArgumentUse.KEEP: CallReading.use_by_keeping,
        ArgumentUse.COLLECT_IN_ANOTHER: CallReading.use_by_collecting,
        ArgumentUse.CHANGE_IN_PLACE: CallReading.use_by_changing,
    }
)
"""
How to follow each use a called unit makes of an argument.
"""

SPECIAL_FUNCTIONS = MappingProxyType(
    {
        "builtins.getattr": CallReading.read_attribute_by_name,
        "builtins.hasattr": CallReading.look_for_attribute,
        "builtins.setattr": CallReading.assign_attribute_by_name,
        "builtins.delattr": CallReading.assign_attribute_by_name,
        "builtins.type": CallReading.class_of_argument,
        "builtins.object.__new__": CallReading.make_plain_instance,
        "builtins.str.__new__": CallReading.make_plain_instance,
        "builtins.int.__new__": CallReading.make_plain_instance,
        "builtins.float.__new__": CallReading.make_plain_instance,
        "builtins.eval": CallReading.run_computed_code,
        "builtins.exec": CallReading.run_computed_code,
        "builtins.compile": CallReading.run_computed_code,
        "builtins.__import__": CallReading.run_computed_code,
        "importlib.import_module": CallReading.run_computed_code,
        "contextlib.ExitStack.enter_context": CallReading.enter_argument,
        "builtins.iter": CallReading.make_iterator,
        "functools.partial": CallReading.make_partial,
    }
)
"""
How to follow each function whose effect depends on more than its description.
"""

SUBCLASS_HOOK = "__subclasshook__"
"""
The method an abstract class is asked by what its subclasses are.
"""

PLAIN_ASSIGNMENTS = frozenset(
    ("builtins.object.__setattr__", "builtins.object.__delattr__")
)
"""
The methods assigning or deleting an attribute without asking the object's class.
"""

RUNNING_ANY_CODE = frozenset(
    (
        "code",
        "copyreg",
        "doctest",
        "gc",
        "importlib",
        "multiprocessing",
        "pickle",
        "pkgutil",
        "pytest",
        "runpy",
        "shelve",
        "timeit",
        "unittest",
    )
)
"""
The modules outside the commit that find the code they run by themselves.
"""

MODE_POSITIONS = MappingProxyType(
    {"builtins.open": 1, "io.open": 1, "pathlib.Path.open": 0}
)
"""
The position of the mode among the arguments of each function opening a file.
"""


# %% a callee's objects as its caller's


@dataclass(frozen=True)
class Translation:
    """
    Turns what a called unit says of its own arguments and objects into what its caller
    knows them as.
    """

    caller: CallReading
    """
    The caller.
    """

    passed: Mapping[str, Value]
    """
    What each parameter received.
    """

    variables: Mapping[str, Value]
    """
    What the variables of the caller the unit sees hold.
    """

    created: ObjectReference
    """
    What stands for every object the unit creates.
    """

    known_sources: dict[frozenset[ValueSource], frozenset[ValueSource]] = field(
        default_factory=dict
    )
    """
    The answers of :meth:`sources` so far, which hold until the caller puts something
    into an object.
    """

    known_references: dict[frozenset[ObjectReference], frozenset[ObjectReference]] = (
        field(default_factory=dict)
    )
    """
    The answers of :meth:`references` so far, which hold as long.
    """

    known_shapes: dict[Shapes, Shapes] = field(default_factory=dict)
    """
    The answers of :meth:`shapes` so far, which hold as long.
    """

    def renewed(self) -> Translation:
        """
        :return: The same after the caller put something into an object.
        """
        return Translation(self.caller, self.passed, self.variables, self.created)

    def references(
        self, references: frozenset[ObjectReference]
    ) -> frozenset[ObjectReference]:
        """
        :param references: Objects as the called unit knows them.
        :return: The same as the caller knows them.
        """
        if references not in self.known_references:
            self.known_references[references] = self.translated_references(references)
        return self.known_references[references]

    def translated_references(
        self, references: frozenset[ObjectReference]
    ) -> frozenset[ObjectReference]:
        """
        :param references: Objects as the called unit knows them.
        :return: As :meth:`references`.
        """
        found: set[ObjectReference] = set()
        for reference in references:
            origin = reference.origin
            if isinstance(origin, CreatedOrigin):
                found.add(self.created)
                continue
            value = None
            if isinstance(origin, ArgumentOrigin):
                value = self.passed.get(origin.name)
            elif (
                isinstance(origin, EnclosingVariableOrigin)
                and origin.unit == self.caller.unit.key
            ):
                value = self.variables.get(
                    origin.name, Value(references=frozenset((UNDECIDED_OBJECT,)))
                )
            if value is None:
                found.add(reference)
            elif reference.is_within:
                found |= self.caller.reached_through(value.references)
            else:
                found |= value.references
        return frozenset(found)

    def sources(self, sources: frozenset[ValueSource]) -> frozenset[ValueSource]:
        """
        :param sources: What decides a value of the called unit.
        :return: What decides it for the caller.
        """
        if sources not in self.known_sources:
            self.known_sources[sources] = self.translated_sources(sources)
        return self.known_sources[sources]

    def translated_sources(
        self, sources: frozenset[ValueSource]
    ) -> frozenset[ValueSource]:
        """
        :param sources: What decides a value of the called unit.
        :return: As :meth:`sources`.
        """
        own: list[ValueSource] = []
        given: list[frozenset[ValueSource]] = []
        for source in sources_of_caller(sources):
            value = None
            if isinstance(source, ArgumentSource):
                value = self.passed.get(source.name)
            elif (
                isinstance(source, EnclosingVariableSource)
                and source.unit == self.caller.unit.key
            ):
                value = self.variables.get(source.name)
            if value is not None:
                own.append(source)
                given.append(self.caller.sources_within(value))
        return sources.difference(own).union(*given)

    def shapes(self, shapes: Shapes) -> Shapes:
        """
        :param shapes: What a value of the called unit may be.
        :return: What it may be for the caller.
        """
        if shapes not in self.known_shapes:
            self.known_shapes[shapes] = self.translated_shapes(shapes)
        return self.known_shapes[shapes]

    def translated_shapes(self, shapes: Shapes) -> Shapes:
        """
        :param shapes: What a value of the called unit may be.
        :return: As :meth:`shapes`.
        """
        found: set[Shape] = set()
        for shape in shapes:
            if isinstance(shape, ArgumentShape):
                found |= self.passed.get(
                    shape.name, Value.unknown(OpenReason.UNKNOWN_CLASS)
                ).shapes
            elif isinstance(shape, (FunctionShape, LibraryShape)) and shape.receiver:
                found.add(replace(shape, receiver=self.value(shape.receiver)))
            elif isinstance(shape, SuspendedShape):
                found.add(replace(shape, site=None))
            elif isinstance(shape, InstanceShape) and shape.arguments:
                found.add(
                    replace(
                        shape,
                        arguments=tuple(self.shapes(held) for held in shape.arguments),
                    )
                )
            else:
                found.add(shape)
        return frozenset(found)

    def value(self, value: Value) -> Value:
        """
        :param value: A value of the called unit.
        :return: The same for the caller.
        """
        return Value(
            self.shapes(value.shapes),
            self.references(value.references),
            self.sources(value.sources),
            value.assumptions,
            value.reasons,
        )
