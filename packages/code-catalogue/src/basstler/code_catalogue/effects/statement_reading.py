"""
Following statements along every path they open.
"""

from __future__ import annotations

import ast
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, replace
from functools import singledispatchmethod
from types import MappingProxyType

from basstler.code_catalogue.effects.call_reading import (
    INITIALIZER,
    UNKNOWN_ARGUMENTS,
    LENGTH_METHODS,
    SUBCLASS_HOOK,
    CallArguments,
    catching,
)
from basstler.code_catalogue.effects.certainty import (
    Assumption,
    Certainty,
    OpenReason,
)
from basstler.code_catalogue.effects.class_table import ClassEntry
from basstler.code_catalogue.effects.code_units import CodeUnit
from basstler.code_catalogue.effects.expression_reading import (
    BINARY_METHODS,
    ClassBody,
    ExpressionReading,
    TriedBlock,
)
from basstler.code_catalogue.effects.knowledge import (
    ReturnedValue,
    SummaryTopic,
    VariableTopic,
)
from basstler.code_catalogue.effects.library import BASE_EXCEPTION, EXCEPTION_GROUP
from basstler.code_catalogue.effects.observations import (
    ArgumentUse,
    Aspect,
    CallEdge,
    ExceptionRaised,
    Guard,
    Handler,
    StoredValue,
    UnitSummary,
)
from basstler.code_catalogue.effects.type_reading import NONE_TYPE
from basstler.code_catalogue.effects.unit_state import ELEMENT, PROVED, Path
from basstler.code_catalogue.effects.values import (
    NOTHING,
    UNDECIDED_OBJECT,
    ArgumentOrigin,
    ArgumentShape,
    ArgumentSource,
    ClassShape,
    CreatedOrigin,
    FunctionShape,
    InstanceShape,
    LibraryShape,
    ObjectReference,
    Shape,
    UndecidedOrigin,
    UnknownShape,
    Value,
)
from basstler.code_catalogue.references import (
    DefinitionPlace,
    UnknownReason,
)
from basstler.code_catalogue.resolution import NameTarget, Resolution
from basstler.code_catalogue.scopes import (
    FunctionNode,
    ImportedName,
    ImportPath,
    QualifiedNamePart,
    ScopeReader,
)

TAKING_ITERABLES = MappingProxyType(
    {
        ast.Add: (
            DefinitionPlace("builtins.list"),
            DefinitionPlace("collections.deque"),
        ),
        ast.BitOr: (DefinitionPlace("builtins.dict"),),
    }
)
"""
The library's collections whose own operator puts all that any iterable gives into them.
"""

ROUNDS = 4
"""
How often a loop is read before what its variables hold is given up on.
"""

STEPS = 60_000
"""
How many statements of one unit are followed, repeats included, before it is given up
on.
"""

# %% loops


@dataclass
class LoopExits:
    """
    The paths leaving a loop's body early.
    """

    breaks: list[Path] = field(default_factory=list)
    """
    Those ending the loop.
    """

    continues: list[Path] = field(default_factory=list)
    """
    Those starting its next round.
    """


# %% statements


@dataclass
class StatementReading(ExpressionReading):
    """
    Follows the statements of a unit.
    """

    loops: list[LoopExits] = field(default_factory=list)
    """
    The loops around the point being read, outermost first.
    """

    handled_names: list[str | None] = field(default_factory=list)
    """
    The name each handler around the point gives the exception it caught.
    """

    steps_left: int = STEPS
    """
    How many more statements are followed.
    """

    # %%% the whole unit

    def read(self) -> None:
        """
        Follow the unit's code, and tell what it shows to the units that asked.
        """
        self.context = self.unit.context
        node = self.unit.node
        if isinstance(node, ast.Module):
            self.run_statements(node.body)
            self.knowledge.tell(SummaryTopic(self.unit.key), self.summary())
            return
        if self.unit.yields or isinstance(node, ast.AsyncFunctionDef):
            self.guards = (Guard(ends_suspended_unit=True),)
        if self.unit.replacement is not None:
            self.leave_open(self.unit.replacement, node, self.unit.node.name)
        self.bind_parameters()
        if isinstance(node, ast.Lambda):
            self.returned = self.evaluate(node.body)
        else:
            self.run_statements(node.body)
            if self.path.is_reached:
                self.give_back(Value.of(NONE_TYPE))
        self.knowledge.tell(SummaryTopic(self.unit.key), self.summary())
        self.follow_passed_parts()

    def bind_parameters(self) -> None:
        """
        Give each parameter what its annotation says of it.
        """
        declared = self.unit.node.args
        positional = [*declared.posonlyargs, *declared.args]
        receiver = self.own_receiver_shape()
        for position, parameter in enumerate((*positional, *declared.kwonlyargs)):
            shapes = (
                frozenset((receiver,))
                if position == 0 and receiver is not None
                else self.parameter_shapes(parameter)
            )
            self.bind_parameter(parameter.arg, shapes)
        for parameter, class_path in (
            (declared.vararg, "builtins.tuple"),
            (declared.kwarg, "builtins.dict"),
        ):
            if parameter is None:
                continue
            held = (
                frozenset((UnknownShape(OpenReason.UNKNOWN_CLASS),))
                if parameter.annotation is None
                else self.annotated_shapes(
                    parameter.annotation, self.unit.signature_context
                )
            )
            text = frozenset((InstanceShape(DefinitionPlace("builtins.str")),))
            arguments = (held,) if class_path == "builtins.tuple" else (text, held)
            self.bind_parameter(
                parameter.arg,
                frozenset((InstanceShape(DefinitionPlace(class_path), arguments),)),
                self.collection_of(parameter),
            )

    def collection_of(self, parameter: ast.arg) -> ObjectReference:
        """
        :param parameter: A ``*`` or ``**`` parameter.
        :return: The collection each call makes for it, holding the call's arguments.
        """
        reference = self.created(self.unit.node, parameter.arg)
        origin = ArgumentOrigin(parameter.arg)
        held = Value(
            references=frozenset((ObjectReference(origin, True),)),
            sources=frozenset((ArgumentSource(parameter.arg),)),
        )
        self.put((reference,), ELEMENT, held)
        return reference

    def own_receiver_shape(self) -> Shape | None:
        """
        :return: What the unit's first parameter is for a method, ``None`` for others.
        """
        unit = self.unit
        if unit.class_place is None or isinstance(unit.node, ast.Lambda):
            return None
        if unit.is_class_method or unit.node.name == "__new__":
            return ClassShape(unit.class_place, is_exact=False)
        if not unit.is_method:
            return None
        return InstanceShape(unit.class_place, is_exact=False)

    def parameter_shapes(self, parameter: ast.arg) -> frozenset[Shape]:
        """
        :param parameter: A parameter.
        :return: What it may be, itself where nothing says.
        """
        own = ArgumentShape(parameter.arg)
        if parameter.annotation is None:
            return frozenset((own,))
        return frozenset(
            own if isinstance(shape, UnknownShape) else shape
            for shape in self.annotated_shapes(
                parameter.annotation, self.unit.signature_context
            )
        )

    def bind_parameter(
        self,
        name: str,
        shapes: frozenset[Shape],
        reference: ObjectReference | None = None,
    ) -> None:
        """
        :param name: A parameter.
        :param shapes: What it may be.
        :param reference: The object it is, ``None`` for the one the caller passes.
        """
        is_annotated = not all(isinstance(shape, ArgumentShape) for shape in shapes)
        value = self.settled(
            Value(
                shapes,
                frozenset((reference or ObjectReference(ArgumentOrigin(name)),)),
                frozenset((ArgumentSource(name),)),
                frozenset((Assumption.ANNOTATIONS_HOLD,))
                if is_annotated
                else frozenset(),
            )
        )
        self.bind_name(name, value, self.unit.node)

    def give_back(self, value: Value) -> None:
        """
        Record what the unit returns.

        :param value: What it returns.
        """
        self.returned = self.returned.joined(value.decided_by(self.path.deciding))

    def summary(self) -> UnitSummary:
        """
        :return: What callers need to know of the unit.
        """
        result = self.annotated_result(self.returned)
        given = result.joined(self.yielded)
        created = frozenset(
            reference
            for reference in (
                *given.references,
                *self.reached_through(given.references),
            )
            if isinstance(reference.origin, CreatedOrigin)
        )
        held = NOTHING
        for reference in created:
            for value in self.contents.get(reference.origin, {}).values():
                held = held.joined(value)
        depth = self.knowledge.depth_told(self.unit.key)
        stored = frozenset(
            StoredValue(origin, attribute, ReturnedValue.of(value, depth))
            for origin, attributes in self.contents.items()
            if not isinstance(origin, (CreatedOrigin, UndecidedOrigin))
            for attribute, value in attributes.items()
        )
        return UnitSummary(
            ReturnedValue.of(result, depth),
            ReturnedValue.of(replace(held, shapes=frozenset()), depth),
            ReturnedValue.of(self.yielded, depth),
            stored,
            frozenset(self.deferred),
            self.may_catch_at_yield,
        )

    def annotated_result(self, value: Value) -> Value:
        """
        :param value: What the unit returns.
        :return: The same with its annotation in place of what the code leaves unknown.
        """
        if isinstance(self.unit.node, ast.Lambda | ast.Module):
            return value
        annotation = self.unit.node.returns
        unknown = {shape for shape in value.shapes if isinstance(shape, UnknownShape)}
        if annotation is None or not unknown or self.unit.yields:
            return value
        return replace(
            value,
            shapes=(value.shapes - unknown)
            | self.annotated_shapes(annotation, self.unit.signature_context),
            assumptions=value.assumptions | {Assumption.ANNOTATIONS_HOLD},
        )

    def summary_of(self, unit: CodeUnit) -> UnitSummary | None:
        self.knowledge.read_first(unit.key)
        return self.knowledge.ask(SummaryTopic(unit.key), self.unit.key)

    # %%% running statements

    def run_statements(self, body: list[ast.stmt]) -> None:
        """
        Follow statements in order.

        :param body: The statements.
        """
        for statement in body:
            if not self.path.is_reached:
                return
            self.steps_left -= 1
            if self.steps_left < 0:
                if self.steps_left == -1:
                    self.leave_open(OpenReason.TOO_COMPLEX, statement)
                    for name in self.path.variables:
                        self.path.variables[name] = Value.unknown(
                            OpenReason.TOO_COMPLEX
                        )
                return
            self.follow(statement)

    @singledispatchmethod
    def follow(self, node: ast.stmt) -> None:
        """
        Follow a statement by its syntax.

        :param node: The statement.
        """
        self.leave_open(OpenReason.UNREADABLE_SYNTAX, node)

    @follow.register
    def follow_expression(self, node: ast.Expr) -> None:
        """
        :param node: An expression standing alone.
        """
        self.evaluate(node.value)

    @follow.register(ast.Pass)
    @follow.register(ast.Global)
    @follow.register(ast.Nonlocal)
    @follow.register(ast.TypeAlias)
    def follow_nothing(self, node: ast.stmt) -> None:
        """
        :param node: A statement that does nothing while the program runs.
        """

    # %%% assignments

    @follow.register
    def follow_assignment(self, node: ast.Assign) -> None:
        """
        :param node: An assignment.
        """
        value = self.evaluate(node.value)
        for target in node.targets:
            self.bind(target, value)

    @follow.register
    def follow_annotated_assignment(self, node: ast.AnnAssign) -> None:
        """
        :param node: An assignment or a declaration with a type.
        """
        if node.value is None:
            return
        value = self.evaluate(node.value)
        written = self.annotated_shapes(node.annotation, self.context)
        is_told_more = any(isinstance(shape, UnknownShape) for shape in value.shapes)
        is_collection = any(
            isinstance(shape, InstanceShape) and shape.is_exact and shape.arguments
            for shape in value.shapes
        ) or not all(
            isinstance(shape, InstanceShape) and not shape.arguments
            for shape in written
        )
        if (is_told_more or is_collection) and not any(
            isinstance(shape, UnknownShape) for shape in written
        ):
            value = replace(
                value,
                shapes=written | self.told_besides(written, value.shapes),
                assumptions=value.assumptions | {Assumption.ANNOTATIONS_HOLD},
            )
        self.bind(node.target, value)

    @follow.register
    def follow_augmented_assignment(self, node: ast.AugAssign) -> None:
        """
        :param node: An operator applied to its target.
        """
        reading = self.as_read(node.target)
        held = self.evaluate(reading)
        given = self.evaluate(node.value)
        name = BINARY_METHODS[type(node.op)]
        in_place = self.change_in_place(held, f"__i{name}__", node)
        self.put(held.references, ELEMENT, self.element(given))
        if isinstance(node.op, ast.Add) and self.only_extends(held):
            combined = self.extend(held, given, node)
        elif in_place is not None and not self.may_decline(held, in_place):
            combined = in_place
        else:
            with self.skipped_if(in_place is not None):
                combined = self.combine(held, given, name, node, node.op, node.value)
            combined = combined if in_place is None else combined.joined(in_place)
            self.take_in(held, given, node)
        value = replace(
            combined,
            references=self.settled(held).references | combined.references,
        )
        self.bind(node.target, value)

    def take_in(self, held: Value, given: Value, node: ast.AugAssign) -> None:
        """
        Follow a collection of the library that an operator puts any iterable into.

        :param held: What the target of the operator held.
        :param given: The other operand.
        :param node: The step.
        """
        use = (
            ArgumentUse.SPREAD
            if isinstance(node.op, ast.BitOr)
            else ArgumentUse.ITERATE
        )
        takes_iterables = any(
            isinstance(shape, InstanceShape)
            and self.knowledge.classes.is_subclass(shape.class_place, place)
            for shape in held.shapes
            for place in TAKING_ITERABLES.get(type(node.op), ())
        )
        if takes_iterables:
            with self.perhaps():
                item = self.iterate(given, node, use)
                if use is ArgumentUse.SPREAD:
                    self.use_first_as_key(item, node)

    def extend(self, held: Value, given: Value, node: ast.AugAssign) -> Value:
        """
        Follow a ``+=`` on a list.

        :param held: The list.
        :param given: What it is extended by, unless its own code answers the operator.
        :param node: The step.
        :return: What the target holds after it.
        """
        answered = self.operate(given, ("__radd__",), CallArguments((held,)), node)
        if answered is not None and not self.may_decline(given, answered):
            return answered
        with self.skipped_if(answered is not None):
            self.operate(given, LENGTH_METHODS, CallArguments(), node)
            self.iterate(given, node)
        return held if answered is None else held.joined(answered)

    def only_extends(self, held: Value) -> bool:
        """
        :param held: What the target of a ``+=`` held.
        :return: Whether it is a list of the library, which takes any iterable.
        """
        return bool(held.shapes) and all(
            isinstance(shape, InstanceShape)
            and shape.is_exact
            and shape.class_place.qualified_name == "builtins.list"
            for shape in held.shapes
        )

    @staticmethod
    def as_read(target: ast.expr) -> ast.expr:
        """
        :param target: What a statement assigns to.
        :return: The same as an expression reading it, at the same place.
        """
        if isinstance(target, ast.Name):
            reading = ast.Name(target.id, ast.Load())
        elif isinstance(target, ast.Attribute):
            reading = ast.Attribute(target.value, target.attr, ast.Load())
        else:
            reading = ast.Subscript(target.value, target.slice, ast.Load())
        return ast.copy_location(reading, target)

    @follow.register
    def follow_deletion(self, node: ast.Delete) -> None:
        """
        :param node: A deletion.
        """
        for target in node.targets:
            if isinstance(target, ast.Name):
                if target.id in self.unit.global_names | self.unit.nonlocal_names:
                    self.bind_name(target.id, NOTHING, target)
                self.path.variables.pop(target.id, None)
            elif isinstance(target, ast.Attribute):
                holder = self.evaluate(target.value)
                self.assign_attribute(holder, target.attr, NOTHING, target)
            elif isinstance(target, ast.Subscript):
                self.assign_item(target, NOTHING)
            elif isinstance(target, (ast.Tuple, ast.List)):
                self.follow_deletion(
                    ast.copy_location(ast.Delete(targets=target.elts), node)
                )

    # %%% leaving

    @follow.register
    def follow_return(self, node: ast.Return) -> None:
        """
        :param node: The end of the unit with a result.
        """
        value = Value.of(NONE_TYPE) if node.value is None else self.evaluate(node.value)
        if self.path.is_reached:
            self.give_back(value)
        self.path.is_reached = False

    @follow.register
    def follow_break(self, node: ast.Break) -> None:
        """
        :param node: The end of the loop around it.
        """
        self.loops[-1].breaks.append(self.path)
        self.path = replace(self.path, is_reached=False)

    @follow.register
    def follow_continue(self, node: ast.Continue) -> None:
        """
        :param node: The start of the next round.
        """
        self.loops[-1].continues.append(self.path)
        self.path = replace(self.path, is_reached=False)

    @follow.register
    def follow_raise(self, node: ast.Raise) -> None:
        """
        :param node: A statement raising an exception.
        """
        if node.cause is not None:
            self.evaluate(node.cause)
        is_again = node.exc is None or (
            isinstance(node.exc, ast.Name) and node.exc.id in self.handled_names[-1:]
        )
        if not is_again:
            self.raise_value(self.evaluate(node.exc), node)
        elif not self.handled_names:
            self.leave_open(
                OpenReason.UNKNOWN_CLASS, node, aspects=frozenset((Aspect.RAISES,))
            )
        self.path.is_reached = False

    def raise_value(self, value: Value, node: ast.Raise) -> None:
        """
        Record that something is raised.

        :param value: An exception or its class.
        :param node: The step.
        """
        self.assume(*value.assumptions)
        raisable = [one for one in value.ordered_shapes if self.may_be_raised(one)]
        if value.shapes and not raisable:
            self.note(
                ExceptionRaised(DefinitionPlace("builtins.TypeError")),
                node,
                value.certainty,
            )
        for shape in raisable:
            certainty = value.certainty
            if isinstance(shape, ClassShape):
                self.construct(shape, CallArguments(), node, certainty)
            if isinstance(shape, (ClassShape, InstanceShape)):
                raised = ExceptionRaised(shape.class_place, shape.is_exact)
            elif (
                isinstance(shape, LibraryShape)
                and shape.path in self.knowledge.library.classes
            ):
                raised = ExceptionRaised(DefinitionPlace(shape.path))
            else:
                self.leave_open(
                    OpenReason.UNKNOWN_CLASS, node, aspects=frozenset((Aspect.RAISES,))
                )
                continue
            self.note(raised, node, certainty)

    def may_be_raised(self, shape: Shape) -> bool:
        """
        :param shape: What something may be.
        :return: Whether Python can raise it, unless it is known to refuse.
        """
        if not isinstance(shape, InstanceShape) or shape.class_place.file is not None:
            return True
        classes = self.knowledge.classes
        inheriting = (
            () if shape.is_exact else classes.subclasses.get(shape.class_place, ())
        )
        return any(
            classes.is_subclass(place, DefinitionPlace(BASE_EXCEPTION)) is not False
            for place in (shape.class_place, *(entry.place for entry in inheriting))
        )

    @follow.register
    def follow_assertion(self, node: ast.Assert) -> None:
        """
        :param node: A check that raises where it does not hold.
        """
        when_true, when_false = self.split(node.test)
        self.path = when_false
        if node.msg is not None:
            self.evaluate(node.msg)
        self.note(ExceptionRaised(DefinitionPlace("builtins.AssertionError")), node)
        self.path = replace(
            when_true,
            has_lost_paths=True,
        )

    # %%% branches

    @follow.register
    def follow_condition(self, node: ast.If) -> None:
        """
        :param node: A branch.
        """
        around = self.path
        when_true, when_false = self.split(node.test)
        self.path = when_true
        self.run_statements(node.body)
        end = self.path
        self.path = when_false
        self.run_statements(node.orelse)
        self.path = around.joined([end, self.path])

    @follow.register
    def follow_match(self, node: ast.Match) -> None:
        """
        :param node: A choice by pattern.
        """
        around = self.path
        subject = self.evaluate(node.subject)
        sources = self.sources_within(subject)
        ends: list[Path] = []
        remaining = around.branch(sources)
        for case in node.cases:
            self.path = remaining.branch(sources)
            always = self.match_pattern(case.pattern, subject, node.subject)
            if case.guard is not None:
                self.path, _otherwise = self.split(case.guard)
                always = False
            self.run_statements(case.body)
            ends.append(self.path)
            if always:
                remaining = replace(remaining, is_reached=False)
                break
        self.path = around.joined([*ends, remaining])

    def match_pattern(
        self, pattern: ast.pattern, subject: Value, written: ast.expr | None
    ) -> bool:
        """
        Follow a pattern, giving its names what they capture.

        :param pattern: The pattern.
        :param subject: What it is matched against.
        :param written: What the subject is written as.
        :return: Whether it always matches.
        """
        if isinstance(pattern, ast.MatchAs):
            always = pattern.pattern is None or self.match_pattern(
                pattern.pattern, subject, written
            )
            if pattern.name is not None:
                value = subject
                if isinstance(pattern.pattern, ast.MatchClass):
                    value = self.as_class(pattern.pattern, subject)
                self.bind_name(pattern.name, value, pattern)
            return always
        if isinstance(pattern, ast.MatchOr):
            matched = [
                self.match_pattern(one, subject, None) for one in pattern.patterns
            ]
            return any(matched)
        if isinstance(pattern, ast.MatchValue):
            given = self.evaluate(pattern.value)
            self.operate(subject, ("__eq__",), CallArguments((given,)), pattern)
        elif isinstance(pattern, ast.MatchSequence):
            item = self.element(subject)
            for one in pattern.patterns:
                self.match_pattern(one, item, None)
        elif isinstance(pattern, ast.MatchStar) and pattern.name is not None:
            kept = self.collection("list", pattern, [subject], (subject.shapes,))
            self.bind_name(pattern.name, kept, pattern)
        elif isinstance(pattern, ast.MatchMapping):
            held = self.mapped(subject, 1)
            for one in pattern.patterns:
                self.match_pattern(one, held, None)
            if pattern.rest is not None:
                self.bind_name(pattern.rest, subject, pattern)
        elif isinstance(pattern, ast.MatchClass):
            matched = self.as_class(pattern, subject)
            asked = self.evaluate(pattern.cls)
            for name in ("__instancecheck__", SUBCLASS_HOOK):
                with self.perhaps():
                    self.operate(asked, (name,), UNKNOWN_ARGUMENTS, pattern)
            if isinstance(written, ast.Name) and written.id in self.path.variables:
                self.path.variables[written.id] = matched
            for one in pattern.patterns:
                self.match_pattern(one, self.held_by(matched), None)
            for name, one in zip(pattern.kwd_attrs, pattern.kwd_patterns, strict=True):
                self.match_pattern(one, self.attribute(matched, name, pattern), None)
        return False

    def as_class(self, pattern: ast.MatchClass, subject: Value) -> Value:
        """
        :param pattern: A pattern naming a class.
        :param subject: What it is matched against.
        :return: The subject as an instance of that class.
        """
        places = self.classes_named(pattern.cls)
        if places is None or self.decide_their_instances(places):
            return replace(
                subject, shapes=frozenset((UnknownShape(OpenReason.UNKNOWN_CLASS),))
            )
        return replace(
            subject,
            shapes=self.instances_among(subject.shapes, places)
            or frozenset(InstanceShape(place, is_exact=False) for place in places),
        )

    # %%% loops

    @follow.register(ast.For)
    @follow.register(ast.AsyncFor)
    def follow_iteration(self, node: ast.For | ast.AsyncFor) -> None:
        """
        :param node: A loop over what something gives.
        """
        iterated = self.evaluate(node.iter)

        def begin() -> None:
            """
            Take the next item.
            """
            self.path = self.path.branch(self.sources_within(iterated))
            use = (
                ArgumentUse.ITERATE_ASYNCHRONOUSLY
                if isinstance(node, ast.AsyncFor)
                else ArgumentUse.ITERATE
            )
            item = self.iterate(iterated, node.iter, use)
            self.path.deciding |= self.sources_within(item)
            self.bind(node.target, item)

        self.repeat(node, begin, lambda path: path)

    @follow.register
    def follow_while(self, node: ast.While) -> None:
        """
        :param node: A loop with a condition.
        """
        left: list[Path] = []

        def begin() -> None:
            """
            Check the condition.
            """
            self.path, when_false = self.split(node.test)
            left[:] = [when_false]

        self.repeat(node, begin, lambda path: left[0])

    def repeat(
        self,
        node: ast.For | ast.AsyncFor | ast.While,
        begin: Callable[[], None],
        finish: Callable[[Path], Path],
    ) -> None:
        """
        Follow a loop until another round shows nothing new.

        :param node: The loop.
        :param begin: Follows what starts each round.
        :param finish: Gives the path on which no further round starts, from the one
            before the round.
        """
        around = self.path
        head = following = around
        exits = LoopExits()
        for number in range(ROUNDS + 1):
            exits = LoopExits()
            self.loops.append(exits)
            self.path = replace(head, variables=dict(head.variables))
            before = self.content_changes
            begin()
            self.run_statements(node.body)
            self.loops.pop()
            following = around.joined([around, self.path, *exits.continues])
            is_settled = (
                following.variables == head.variables and before == self.content_changes
            )
            if is_settled:
                break
            head = following
            if number == ROUNDS - 1:
                head.variables = {
                    name: value
                    if around.variables.get(name) == value
                    else Value.unknown(OpenReason.TOO_COMPLEX, value.sources)
                    for name, value in following.variables.items()
                }
        after = finish(replace(head, variables=dict(head.variables)))
        self.path = replace(
            after,
            is_conditional=after.is_conditional
            or bool(exits.breaks)
            or following.has_lost_paths,
            has_lost_paths=after.has_lost_paths or following.has_lost_paths,
            deciding=after.deciding.union(
                following.deciding, *(path.deciding for path in exits.breaks)
            ),
        )
        self.run_statements(node.orelse)
        self.path = around.joined([self.path, *exits.breaks])

    # %%% handlers

    @follow.register(ast.Try)
    @follow.register(ast.TryStar)
    def follow_try(self, node: ast.Try | ast.TryStar) -> None:
        """
        :param node: A statement with handlers or a final block.
        """
        around = self.path
        handlers = tuple(
            self.handler(one, isinstance(node, ast.TryStar)) for one in node.handlers
        )
        final = (self.guard_of_final(node.finalbody),) if node.finalbody else ()
        whole = TriedBlock()
        self.tried_blocks.append(whole)
        block = TriedBlock()
        self.tried_blocks.append(block)
        self.path = replace(around, variables=dict(around.variables))
        guards = (Guard(handlers), *final) if handlers else final
        with self.within(*guards):
            self.run_statements(node.body)
        self.tried_blocks.pop()
        ends: list[Path] = []
        with self.within(*final):
            after_body = self.path
            self.run_statements(node.orelse)
            ends.append(self.path)
            for written, handler in zip(node.handlers, handlers, strict=True):
                self.path = self.interrupted(around, block)
                if isinstance(node, ast.TryStar):
                    self.follow_group_handler(written, handler)
                else:
                    self.follow_handler(written, handler)
                ends.append(self.path)
        self.tried_blocks.pop()
        joined = around.joined(ends)
        if after_body.is_reached and joined.is_reached and not node.handlers:
            joined = ends[0]
        self.path = joined
        if node.finalbody:
            self.follow_final(node.finalbody, around, whole)

    def follow_final(
        self, body: list[ast.stmt], around: Path, whole: TriedBlock
    ) -> None:
        """
        Follow a final block, which runs after an exception too.

        :param body: The block.
        :param around: The path before the whole statement.
        :param whole: What happened in the statement before it.
        """
        regular = self.path
        interrupted = self.interrupted(around, whole)
        if not regular.is_reached:
            self.path = interrupted
            self.path.is_conditional = around.is_conditional
            self.run_statements(body)
            self.path.is_reached = False
            return
        joined = around.joined([regular, interrupted])
        self.path = replace(regular, variables={**joined.variables}, is_reached=True)
        self.run_statements(body)

    def interrupted(self, around: Path, block: TriedBlock) -> Path:
        """
        :param around: The path before a block.
        :param block: What happened in it.
        :return: The path an exception leaving the block anywhere takes.
        """
        path = around.branch(block.sources)
        for name, value in block.assigned.items():
            known = around.variables.get(name)
            path.variables[name] = value if known is None else known.joined(value)
        return path

    def guard_of_final(self, body: list[ast.stmt]) -> Guard:
        """
        :param body: A final block.
        :return: What it does with an exception.
        """
        always_leaves = any(
            isinstance(statement, (ast.Return, ast.Break, ast.Continue))
            for statement in body
        )
        if always_leaves:
            return replace(catching(BASE_EXCEPTION), may_replace=True)
        return Guard(may_discard=self.leaves(body), may_replace=True)

    @staticmethod
    def leaves(body: list[ast.stmt]) -> bool:
        """
        :param body: A final block.
        :return: Whether it can leave in a way that discards an exception.
        """
        return any(
            isinstance(node, (ast.Return, ast.Break, ast.Continue))
            for statement in body
            for node in ast.walk(statement)
        )

    def handler(self, node: ast.ExceptHandler, is_group: bool) -> Handler:
        """
        :param node: An ``except`` clause.
        :param is_group: Whether it takes exceptions out of a group.
        :return: What it catches.
        """
        with self.perhaps():
            caught = (
                (DefinitionPlace(BASE_EXCEPTION),)
                if node.type is None
                else self.classes_named(node.type)
            )
        name = self.name_kept(node)
        raises_again = any(
            isinstance(one, ast.Raise)
            and (
                one.exc is None
                or (isinstance(one.exc, ast.Name) and one.exc.id == name)
            )
            for one in ast.walk(node)
        )
        return Handler(None if is_group else caught, raises_again)

    def follow_group_handler(self, node: ast.ExceptHandler, handler: Handler) -> None:
        """
        Follow an ``except*`` clause, whose exceptions leave it within a group.

        :param node: The clause.
        :param handler: What it catches.
        """
        if any(isinstance(one, (ast.Raise, ast.Call)) for one in ast.walk(node)):
            self.note(
                ExceptionRaised(DefinitionPlace(EXCEPTION_GROUP), is_exact=False),
                node,
                Certainty.resting_on((), (OpenReason.MAY_BE_DISCARDED,)),
            )
        with self.within(Guard(may_discard=True)):
            self.follow_handler(node, handler)

    @staticmethod
    def name_kept(node: ast.ExceptHandler) -> str | None:
        """
        :param node: An ``except`` clause.
        :return: The name that is the caught exception all through the clause, ``None``
            when there is none.
        """
        is_bound_again = any(
            isinstance(one, ast.Name)
            and one.id == node.name
            and not isinstance(one.ctx, ast.Load)
            for one in ast.walk(node)
        )
        return None if is_bound_again else node.name

    def follow_handler(self, node: ast.ExceptHandler, handler: Handler) -> None:
        """
        Follow an ``except`` clause.

        :param node: The clause.
        :param handler: What it catches.
        """
        if node.name is not None:
            shapes = (
                frozenset((UnknownShape(OpenReason.UNKNOWN_CLASS),))
                if handler.caught is None
                else frozenset(
                    InstanceShape(place, is_exact=False) for place in handler.caught
                )
            )
            self.bind_name(
                node.name,
                Value(shapes, frozenset((UNDECIDED_OBJECT,)), self.path.deciding),
                node,
            )
        self.handled_names.append(self.name_kept(node))
        self.run_statements(node.body)
        self.handled_names.pop()
        if node.name is not None:
            self.path.variables.pop(node.name, None)

    @follow.register(ast.With)
    @follow.register(ast.AsyncWith)
    def follow_with(self, node: ast.With | ast.AsyncWith) -> None:
        """
        :param node: A statement running code around its block.
        """
        self.follow_managers(
            list(node.items), node.body, isinstance(node, ast.AsyncWith)
        )

    def follow_managers(
        self, items: list[ast.withitem], body: list[ast.stmt], is_asynchronous: bool
    ) -> None:
        """
        Follow a block with context managers around it.

        :param items: The context managers, outermost first.
        :param body: The block.
        :param is_asynchronous: Whether the statement awaits them.
        """
        if not items:
            self.run_statements(body)
            return
        item, *others = items
        around = self.path
        guard = self.suppressing_guard(item.context_expr)
        value = self.evaluate(item.context_expr)
        given, may_discard = self.enter(value, item.context_expr, is_asynchronous)
        if guard is None:
            guard = Guard(may_discard=may_discard, may_replace=True)
        block = TriedBlock()
        self.tried_blocks.append(block)
        if item.optional_vars is not None:
            self.bind(item.optional_vars, given)
        with self.within(guard):
            self.follow_managers(others, body, is_asynchronous)
        self.tried_blocks.pop()
        if guard.may_catch:
            self.path = around.joined([self.path, self.interrupted(around, block)])

    def suppressing_guard(self, written: ast.expr) -> Guard | None:
        """
        :param written: A context manager.
        :return: What it catches when it is the library's for discarding exceptions,
            ``None`` for any other.
        """
        if not isinstance(written, ast.Call) or not isinstance(
            written.func, (ast.Name, ast.Attribute)
        ):
            return None
        if self.outside_path(written.func) != "contextlib.suppress":
            return None
        return Guard(tuple(Handler(self.classes_named(one)) for one in written.args))

    # %%% definitions

    @follow.register(ast.FunctionDef)
    @follow.register(ast.AsyncFunctionDef)
    def follow_function(self, node: FunctionNode) -> None:
        """
        :param node: A function definition.
        """
        decorators = [self.decorator_value(one) for one in node.decorator_list]
        value = self.defined(node, node.name)
        self.follow_defaults(node, value)
        if ScopeReader.is_overload(node):
            return
        units = [
            self.knowledge.units[shape.unit]
            for shape in value.shapes
            if isinstance(shape, FunctionShape)
        ]
        if any(unit.replacement is not None for unit in units):
            self.note_used_as_value(value)
            replaced = value
            for decorator, written in zip(
                reversed(decorators), reversed(node.decorator_list), strict=True
            ):
                replaced = self.call(decorator, CallArguments((replaced,)), written)
            value = self.perhaps_replaced(value, units)
        if self.class_bodies:
            self.path.variables[node.name] = value
            return
        self.bind_name(node.name, value, node)

    def follow_defaults(self, node: FunctionNode, function: Value) -> None:
        """
        Follow the default values of a function, and tell it which are generators.

        :param node: Its definition.
        :param function: The function.
        """
        declared = node.args
        positional = [*declared.posonlyargs, *declared.args]
        with_default = positional[len(positional) - len(declared.defaults) :]
        defaults = (*declared.defaults, *declared.kw_defaults)
        for parameter, default in zip(
            (*with_default, *declared.kwonlyargs), defaults, strict=True
        ):
            if default is None:
                continue
            generators = self.generators_in(self.evaluate(default))
            for shape in function.shapes if generators.shapes else ():
                if isinstance(shape, FunctionShape):
                    self.knowledge.add(
                        VariableTopic(shape.unit, parameter.arg), generators
                    )

    def decorator_value(self, node: ast.expr) -> Value:
        """
        :param node: A decorator.
        :return: What is applied to the function below it.
        """
        return (
            self.name_value(node, self.context)
            if isinstance(node, ast.Name)
            else self.evaluate(node)
        )

    @follow.register
    def follow_class(self, node: ast.ClassDef) -> None:
        """
        :param node: A class definition.
        """
        for one in (*node.bases, *(keyword.value for keyword in node.keywords)):
            self.evaluate(one)
        module = self.unit.reader.module
        place = DefinitionPlace(
            self.context.member_path(node.name).qualified_name(module.path.name),
            module.file,
        )
        entry = self.knowledge.classes.entries.get(place)
        if entry is None or entry.code.node is not node:
            self.leave_open(OpenReason.UNKNOWN_NAME, node, node.name)
            self.bind_name(node.name, Value.unknown(OpenReason.UNKNOWN_NAME), node)
            return
        outer = self.context
        around = self.path.variables
        self.class_bodies.append(ClassBody(place, around))
        self.context = entry.code.body
        self.path.variables = dict(around)
        self.run_statements(node.body)
        self.name_descriptors(entry, node)
        self.make_members(entry, node)
        self.context = outer
        self.class_bodies.pop()
        self.path.variables = around
        self.start_subclass(entry, node)
        self.ask_metaclass(entry, node)
        value = self.class_value(place)
        for decorator in reversed(node.decorator_list) if entry.is_rewritten else ():
            self.call(
                self.decorator_value(decorator), CallArguments((value,)), decorator
            )
        self.bind_name(node.name, value, node)

    def name_descriptors(self, entry: ClassEntry, node: ast.ClassDef) -> None:
        """
        Follow a new class telling the descriptors its body assigns their name.

        :param entry: The class.
        :param node: Its definition.
        """
        shape = ClassShape(entry.place)
        for name in sorted(entry.body_names & self.path.variables.keys()):
            written = Value.of(InstanceShape(DefinitionPlace("builtins.str")))
            self.ask_descriptor(
                self.path.variables[name],
                "__set_name__",
                (Value.of(shape), written),
                node,
            )

    def make_members(self, entry: ClassEntry, node: ast.ClassDef) -> None:
        """
        Follow a new enumeration making its members.

        :param entry: The class.
        :param node: Its definition.
        """
        if not self.is_enumeration(entry.place):
            return
        shape = ClassShape(entry.place)
        for method in ("_generate_next_value_", "__new__", INITIALIZER):
            defining = self.first_defining(shape, method)
            if isinstance(defining, ClassEntry) and method in defining.functions:
                with self.perhaps():
                    self.call_alternatives(
                        [*defining.functions[method]],
                        Value.of(InstanceShape(entry.place)),
                        UNKNOWN_ARGUMENTS,
                        node,
                        PROVED,
                    )

    def start_subclass(self, entry: ClassEntry, node: ast.ClassDef) -> None:
        """
        Follow what a base class does with a new subclass.

        :param entry: The subclass.
        :param node: Its definition.
        """
        for base in self.knowledge.classes.lookup_order(entry.place)[1:]:
            if not isinstance(base, ClassEntry):
                continue
            units = base.functions.get("__init_subclass__", ())
            if units:
                receiver = Value.of(ClassShape(entry.place))
                self.call_alternatives(
                    [*units],
                    receiver,
                    CallArguments(
                        unpacked=Value.unknown(OpenReason.UNKNOWN_CLASS)
                        if node.keywords
                        else None
                    ),
                    node,
                    PROVED,
                )
                return

    def ask_metaclass(self, entry: ClassEntry, node: ast.ClassDef) -> None:
        """
        Follow the metaclass making a class.

        :param entry: The class.
        :param node: Its definition.
        """
        for base in self.knowledge.classes.lookup_order(entry.place):
            if isinstance(base, ClassEntry) and base.metaclass is not None:
                metaclass = self.evaluated_elsewhere(
                    base.metaclass, base.code.reader, base.code.generic
                )
                self.call(metaclass, UNKNOWN_ARGUMENTS, node)
                return

    # %%% imports

    @follow.register(ast.Import)
    @follow.register(ast.ImportFrom)
    def follow_import(self, node: ast.Import | ast.ImportFrom) -> None:
        """
        :param node: An import.
        """
        reader = self.unit.reader
        for imported in reader.module.scope_reader.names_imported_by(node):
            target = reader.imports.imported(imported.path, reader.module.file)
            self.run_packages(imported, node)
            for module in self.modules_loaded(imported, node):
                self.run_module(
                    reader.imports.imported(module, reader.module.file), node
                )
            if isinstance(node, ast.ImportFrom):
                self.ask_for_name(imported, node)
            if imported.bound_name == "*":
                continue
            self.bind_name(imported.bound_name, self.target_value(target), node)

    def run_packages(
        self, imported: ImportedName, node: ast.Import | ast.ImportFrom
    ) -> None:
        """
        Follow the packages around the module an import loads, which run before it.

        :param imported: A name the import binds.
        :param node: The import.
        """
        reader = self.unit.reader
        separator = QualifiedNamePart.SEPARATOR
        path = imported.path
        parts, level = path.parts[: path.module_length], path.level
        if isinstance(node, ast.Import):
            parts = tuple(imported.written_path.split(separator))
        for length in range(1, len(parts)):
            package = reader.imports.imported(
                ImportPath(parts[:length], level, length), reader.module.file
            )
            if (
                isinstance(package, NameTarget)
                and package.file is not None
                and not self.unit.key.place.qualified_name.startswith(
                    f"{package.qualified_name}{separator}"
                )
            ):
                self.run_module(package, node)

    @staticmethod
    def modules_loaded(
        imported: ImportedName, node: ast.Import | ast.ImportFrom
    ) -> Iterator[ImportPath]:
        """
        :param imported: A name an import binds.
        :param node: The import.
        :return: What the import may load as modules.
        """
        path = imported.path
        if isinstance(node, ast.Import):
            parts = tuple(imported.written_path.split(QualifiedNamePart.SEPARATOR))
            yield ImportPath(parts, module_length=1)
            return
        if path.module_length:
            yield ImportPath(
                path.parts[: path.module_length], path.level, path.module_length
            )
        if imported.bound_name != "*":
            yield path

    def ask_for_name(self, imported: ImportedName, node: ast.ImportFrom) -> None:
        """
        Follow the function of a module that answers the import of a missing name.

        :param imported: A name the import takes from the module.
        :param node: The import.
        """
        path = imported.path
        length = path.module_length
        module = self.unit.reader.imports.imported(
            ImportPath(path.parts[:length], path.level, length),
            self.unit.reader.module.file,
        )
        if isinstance(module, NameTarget):
            self.asked_of_module(
                DefinitionPlace(module.qualified_name, module.file),
                path.parts[-1],
                node,
            )

    def run_module(self, target: Resolution, node: ast.Import | ast.ImportFrom) -> None:
        """
        Follow the module an import loads, which runs if nothing has loaded it yet.

        :param target: What the import names.
        :param node: The import.
        """
        if isinstance(target, UnknownReason):
            self.leave_open(OpenReason.UNKNOWN_NAME, node, may_call_back=False)
            return
        if target.file is not None:
            module = self.knowledge.modules_by_file.get(target.file)
            is_module = module is not None and (
                module.place.qualified_name == target.qualified_name
            )
            if is_module and target.file != self.unit.key.place.file:
                self.note_call(
                    CallEdge(module),
                    node,
                    Certainty.resting_on((Assumption.BRANCHES_ARE_TAKEN,)),
                )
            return
        if target.is_standard:
            self.assume(Assumption.LIBRARY_IS_DESCRIBED)
            return
        self.note_possible_raise("builtins.ImportError", node)
        self.leave_open(
            OpenReason.OUTSIDE_COMMIT,
            node,
            target.qualified_name,
            may_call_back=False,
        )
