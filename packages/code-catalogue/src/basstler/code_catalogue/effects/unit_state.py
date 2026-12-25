"""
The state of reading one unit: its variables, the objects it handles and what it was
seen to do.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable, Iterator
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, field, replace

from basstler.code_catalogue.effects.certainty import (
    Assumption,
    Certainty,
    OpenReason,
)
from basstler.code_catalogue.effects.code_units import CodeUnit
from basstler.code_catalogue.effects.knowledge import (
    HELD_DEPTH,
    AttributeTopic,
    CollectedPartsTopic,
    KeptGeneratorTopic,
    CommitKnowledge,
)
from basstler.code_catalogue.effects.library import GENERATOR, WORLD_CLASSES
from basstler.code_catalogue.effects.observations import (
    ANY_NUMBER,
    EVERY_ASPECT,
    ArgumentUse,
    Aspect,
    CallEdge,
    DeferredUse,
    Effect,
    ExceptionRaised,
    Gap,
    Guard,
    Observations,
    Occurrence,
    OutsideCall,
    PassedCount,
    PassedValue,
    Spot,
    StoredValue,
)
from basstler.code_catalogue.effects.values import (
    origins_of,
    NOTHING,
    UNDECIDED_OBJECT,
    ArgumentOrigin,
    ArgumentShape,
    ClassShape,
    CreatedOrigin,
    ModuleValueOrigin,
    FunctionShape,
    InstanceShape,
    LibraryShape,
    ModuleShape,
    ObjectReference,
    Origin,
    Shape,
    Shapes,
    SuspendedShape,
    Suspension,
    UnitKey,
    UnknownShape,
    Value,
    ValueSource,
)
from basstler.code_catalogue.python_source import LineSpan
from basstler.code_catalogue.references import DefinitionPlace

ELEMENT = "[]"
"""
Stands for the attribute an object's elements are kept in.
"""

PROVED = Certainty.resting_on()
"""
The certainty of what the source shows outright.
"""

GENERATOR_USES = frozenset(
    (
        ArgumentUse.ITERATE,
        ArgumentUse.ITERATE_LATER,
        ArgumentUse.COLLECT,
        ArgumentUse.SPREAD,
        ArgumentUse.ADVANCE,
        ArgumentUse.KEEP,
    )
)
"""
What a unit does with an argument that may be a generator, where that matters.
"""

STORING_USES = frozenset((ArgumentUse.KEEP, ArgumentUse.COLLECT_IN_ANOTHER))
"""
The uses that only put an argument somewhere.
"""

# %% one path through the code


@dataclass
class Path:
    """
    What holds at one point of a unit, on the paths leading there.
    """

    variables: dict[str, Value] = field(default_factory=dict)
    """
    What each variable bound so far holds.
    """

    is_reached: bool = True
    """
    Whether any path leads there.
    """

    is_conditional: bool = False
    """
    Whether some condition decides if the program gets there.
    """

    deciding: frozenset[ValueSource] = frozenset()
    """
    What decides those conditions.
    """

    has_lost_paths: bool = False
    """
    Whether an earlier branch left for good, so what follows is conditional.
    """

    def branch(self, deciding: Iterable[ValueSource]) -> Path:
        """
        :param deciding: What decides whether the branch is taken.
        :return: The start of a branch taken on some condition.
        """
        return replace(
            self,
            variables=dict(self.variables),
            is_conditional=True,
            deciding=self.deciding.union(deciding),
            has_lost_paths=False,
        )

    def joined(self, branches: list[Path]) -> Path:
        """
        :param branches: Every way on from this point.
        :return: The point where they meet again.
        """
        reached = [path for path in branches if path.is_reached]
        if not reached:
            return replace(self, is_reached=False)
        has_lost = len(reached) < len(branches) or any(
            path.has_lost_paths for path in reached
        )
        deciding = frozenset().union(*(path.deciding for path in branches))
        variables: dict[str, Value] = {}
        for name in dict.fromkeys(name for path in reached for name in path.variables):
            values = [
                path.variables[name] for path in reached if name in path.variables
            ]
            if all(value == values[0] for value in values):
                variables[name] = values[0]
            else:
                variables[name] = values[0].joined(*values[1:]).decided_by(deciding)
        return Path(
            variables,
            True,
            self.is_conditional or has_lost,
            self.deciding | deciding if has_lost else self.deciding,
            self.has_lost_paths or has_lost,
        )


# %% the unit


@dataclass
class UnitState:
    """
    Records what one unit does as its code is followed.
    """

    knowledge: CommitKnowledge
    """
    What is known of the rest of the commit.
    """

    unit: CodeUnit
    """
    The unit.
    """

    path: Path = field(default_factory=Path)
    """
    The point the reading is at.
    """

    contents: dict[Origin, dict[str | None, Value]] = field(default_factory=dict)
    """
    What the unit was seen to put into objects, by attribute; under no name where the
    attribute is unknown.
    """

    content_changes: int = 0
    """
    How often what it puts into objects has grown.
    """

    contents_told: dict[Origin, dict[tuple[bool, str | None], Value]] = field(
        default_factory=dict
    )
    """
    The answers of :meth:`held_in` since something was last put into each object.
    """

    reached: dict[frozenset[ObjectReference], frozenset[ObjectReference]] = field(
        default_factory=dict
    )
    """
    What each group of objects asked for reaches.
    """

    sources_reached: dict[frozenset[ObjectReference], frozenset[ValueSource]] = field(
        default_factory=dict
    )
    """
    The answers of :meth:`sources_within` for the objects asked about since
    :attr:`reached_at`.
    """

    reached_at: int = 0
    """
    The value of :attr:`content_changes` those answers hold for.
    """

    observed: Observations = field(default_factory=Observations)
    """
    What it was seen to do.
    """

    for_some_callers: Observations = field(default_factory=Observations)
    """
    What it does besides when a caller passes a part of the outside world.
    """

    may_catch_at_yield: bool = False
    """
    Whether an exception thrown in where the unit yields may stay in it.
    """

    first_names: dict[ObjectReference, ObjectReference] = field(default_factory=dict)
    """
    Each object created here that a module or class body binds, as the first name it was
    given there.
    """

    guards: tuple[Guard, ...] = ()
    """
    What stands around the point, innermost first.
    """

    returned: Value = NOTHING
    """
    What it was seen to return.
    """

    yielded: Value = NOTHING
    """
    What it was seen to give as a generator.
    """

    deferred: dict[DeferredUse, ast.AST] = field(default_factory=dict)
    """
    Its uses of arguments whose class only callers know, each with a step having it.
    """

    stored: set[StoredValue] = field(default_factory=set)
    """
    What it puts into objects that outlive it.
    """

    through: UnitKey | None = None
    """
    The called unit whose use of an argument is being followed.
    """

    followed: DeferredUse | None = None
    """
    That use, ``None`` while the unit's own steps are read.
    """

    is_in_library: bool = False
    """
    Whether what is followed is done by a function of the library that :attr:`through`
    calls, so that nothing else tells the steps it leaves open.
    """

    is_run_later: bool = False
    """
    Whether what is read runs only once something iterates over what it gives.
    """

    run_later: set[ast.expr] = field(default_factory=set)
    """
    The expressions giving an iterator that runs code of its own.
    """

    sites: dict[tuple[int, str], int] = field(default_factory=dict)
    """
    The number of each expression that creates objects.
    """

    # %%% recording

    def spot(self, node: ast.AST) -> Spot:
        """
        :param node: A step.
        :return: Its place.
        """
        return Spot(
            LineSpan(node.lineno, node.end_lineno), node.col_offset, node.end_col_offset
        )

    def occurrence(
        self,
        node: ast.AST,
        certainty: Certainty = PROVED,
        guards: tuple[Guard, ...] = (),
    ) -> Occurrence:
        """
        :param node: The step doing something.
        :param certainty: How certain it is once the program gets there.
        :param guards: What stands around it that matters.
        :return: How it comes to happen.
        """
        if self.is_run_later:
            certainty = certainty.combined_with(
                Certainty.resting_on((), (OpenReason.RUN_WHEN_ITERATED,))
            )
        if self.path.is_conditional or self.through is not None:
            certainty = certainty.combined_with(
                Certainty.resting_on((Assumption.BRANCHES_ARE_TAKEN,))
            )
        return Occurrence(self.spot(node), certainty, guards)

    def assume(self, *assumptions: Assumption) -> None:
        """
        :param assumptions: What must hold for the unit to do nothing else; that a
            branch is taken only ever adds to what it does.
        """
        self.observed.assumptions.update(
            one for one in assumptions if one is not Assumption.BRANCHES_ARE_TAKEN
        )

    def note(
        self, effect: Effect, node: ast.AST, certainty: Certainty = PROVED
    ) -> None:
        """
        Record an effect, unless no path leads there.

        :param effect: The effect.
        :param node: The step having it.
        :param certainty: How certain it is once the program gets there.
        """
        if not self.path.is_reached:
            return
        guards = self.guards if isinstance(effect, ExceptionRaised) else ()
        self.observed.keep(
            self.observed.effects,
            (effect, guards),
            self.occurrence(node, certainty, guards),
        )

    def note_call(
        self, edge: CallEdge, node: ast.AST, certainty: Certainty = PROVED
    ) -> None:
        """
        Record a call of the commit's code.

        :param edge: The call.
        :param node: The step making it.
        :param certainty: How certain it is once the program gets there.
        """
        if self.path.is_reached:
            self.observed.keep(
                self.observed.calls,
                (edge, self.guards),
                self.occurrence(node, certainty, self.guards),
            )

    def note_outside_call(
        self, path: str, node: ast.AST, certainty: Certainty = PROVED
    ) -> None:
        """
        Record a call of something outside the commit.

        :param path: Its dotted path.
        :param node: The step making it.
        :param certainty: How certain it is once the program gets there.
        """
        if self.path.is_reached:
            self.observed.keep(
                self.observed.outside_calls,
                OutsideCall(self.knowledge.library.shown(path)),
                self.occurrence(node, certainty),
            )

    def leave_open(
        self,
        reason: OpenReason,
        node: ast.AST,
        called_name: str | None = None,
        aspects: frozenset[Aspect] = EVERY_ASPECT,
        may_call_back: bool = True,
        argument: str | None = None,
    ) -> None:
        """
        Record something the source does not decide.

        :param reason: Why it is open.
        :param node: The step.
        :param called_name: As :attr:`Gap.called_name`.
        :param aspects: What it leaves open.
        :param may_call_back: As :attr:`Gap.may_call_back`.
        :param argument: As :attr:`Gap.argument`.
        """
        if not self.path.is_reached:
            return
        guards = self.guards if Aspect.RAISES in aspects else ()
        self.observed.keep(
            self.observed.gaps,
            (Gap(reason, aspects, called_name, may_call_back, argument), guards),
            self.occurrence(node, Certainty.resting_on((), (reason,)), guards),
        )

    def defer(
        self,
        shape: Shape,
        value: Value,
        use: ArgumentUse,
        node: ast.AST,
        names: tuple[str, ...] = (),
        passed: PassedCount = ANY_NUMBER,
        keeper: DefinitionPlace | None = None,
    ) -> None:
        """
        Leave a use of an argument to the callers, when they may know more of its class.

        :param shape: One thing the argument may be.
        :param value: The argument.
        :param use: What is done with it.
        :param node: The step doing it.
        :param names: As :attr:`DeferredUse.names`.
        :param passed: As :attr:`DeferredUse.passed`.
        :param keeper: As :attr:`DeferredUse.keeper`.
        """
        guards = self.guards_of_use
        if isinstance(shape, ArgumentShape):
            deferred = DeferredUse(shape.name, use, names, passed, guards, keeper)
            self.deferred.setdefault(deferred, node)
        elif self.may_be_of_the_world(shape) or (
            use in GENERATOR_USES and self.may_be_generator(shape)
        ):
            for name in self.arguments_in(value):
                deferred = DeferredUse(
                    name, use, names, passed, guards, keeper, is_annotated=True
                )
                self.deferred.setdefault(deferred, node)
            if use not in STORING_USES and self.may_be_collected(shape, value):
                self.leave_open(OpenReason.UNKNOWN_CLASS, node, *names[:1])

    def may_be_collected(self, shape: InstanceShape, value: Value) -> bool:
        """
        :param shape: What an object is annotated as.
        :param value: The object.
        :return: Whether it may be a part of the outside world some collection holds,
            and nothing else tells so.
        """
        if (
            self.is_in_library
            or value.references
            and not any(
                reference.is_within or reference == UNDECIDED_OBJECT
                for reference in value.references
            )
        ):
            return False
        collected = self.knowledge.value(CollectedPartsTopic(), self.unit.key)
        return any(
            self.knowledge.classes.is_subclass(part.class_place, shape.class_place)
            for part in collected.shapes - value.shapes
        )

    @property
    def guards_of_use(self) -> tuple[Guard, ...]:
        """
        What stands around the step being read in the unit that contains it.
        """
        return self.guards if self.followed is None else self.followed.guards

    @contextmanager
    def run_when_iterated(self, node: ast.AST) -> Iterator[None]:
        """
        Read an expression that gives an iterator, whose code runs as items are asked
        for, and remember whether that does anything.

        :param node: The expression.
        """
        around, before = self.is_run_later, self.observed.size
        self.is_run_later = around or node in self.unit.kept_expressions
        yield
        self.is_run_later = around
        if self.observed.size > before:
            self.run_later.add(node)

    def as_generator(self, value: Value, node: ast.AST) -> Value:
        """
        :param value: The iterator an expression gives.
        :param node: The expression.
        :return: The same, told apart where it runs code of its own.
        """
        if node not in self.run_later:
            return value
        return replace(
            value,
            shapes=frozenset(
                replace(shape, class_place=GENERATOR)
                if isinstance(shape, InstanceShape)
                and shape.class_place.qualified_name == "builtins.iterator"
                else shape
                for shape in value.shapes
            ),
        )

    def keep_in_collection(self, value: Value, node: ast.AST) -> None:
        """
        Tell every unit which parts of the outside world a collection holds.

        :param value: What is put into it.
        :param node: The step doing it.
        """
        for shape in value.ordered_shapes:
            self.defer(shape, value, ArgumentUse.COLLECT_IN_ANOTHER, node)
        parts = self.parts_of_the_world(value)
        if parts.shapes:
            self.knowledge.add(CollectedPartsTopic(), parts)

    def keep_in_field(
        self, name: str, keeper: DefinitionPlace, value: Value, node: ast.AST
    ) -> None:
        """
        Tell every unit which parts of the outside world a field is assigned, which its
        annotation does not tell.

        :param name: The field's name.
        :param keeper: The class declaring it.
        :param value: What it is assigned.
        :param node: The step assigning it.
        """
        for shape in value.ordered_shapes:
            self.defer(shape, value, ArgumentUse.KEEP, node, (name,), keeper=keeper)
        parts = self.parts_not_annotated(value)
        if parts.shapes:
            self.knowledge.add(AttributeTopic(name, keeper), parts)
        generators = self.generators_in(value)
        if generators.shapes:
            self.knowledge.add(KeptGeneratorTopic(name), generators)

    def parts_not_annotated(self, value: Value) -> Value:
        """
        :param value: A value.
        :return: It as far as an annotation of it does not tell what using it does.
        """
        return replace(
            value,
            shapes=self.parts_of_the_world(value).shapes
            | self.generators_in(value).shapes,
        )

    @staticmethod
    def generators_in(value: Value) -> Value:
        """
        :param value: A value.
        :return: It as far as it is known to run code once iterated over.
        """
        return replace(
            value,
            shapes=frozenset(
                shape
                for shape in value.shapes
                if (
                    isinstance(shape, SuspendedShape)
                    and shape.suspension is Suspension.ITERATION
                )
                or (isinstance(shape, InstanceShape) and shape.class_place == GENERATOR)
            ),
        )

    def may_be_generator(self, shape: Shape) -> bool:
        """
        :param shape: What an object is annotated as.
        :return: Whether a generator may be passed for it.
        """
        return (
            isinstance(shape, InstanceShape)
            and shape.class_place != GENERATOR
            and self.knowledge.classes.is_subclass(GENERATOR, shape.class_place) is True
        )

    @staticmethod
    def parts_of_the_world(value: Value) -> Value:
        """
        :param value: A value.
        :return: It as far as it is known to be a part of the outside world.
        """
        return replace(
            value,
            shapes=frozenset(
                shape
                for shape in value.shapes
                if isinstance(shape, InstanceShape)
                and shape.class_place.qualified_name in WORLD_CLASSES
            ),
        )

    def may_be_of_the_world(self, shape: Shape) -> bool:
        """
        :param shape: What an object is annotated as.
        :return: Whether a part of the outside world may be passed for it.
        """
        return isinstance(shape, InstanceShape) and any(
            shape.class_place != world
            and self.knowledge.classes.is_subclass(world, shape.class_place)
            for world in map(DefinitionPlace, WORLD_CLASSES)
        )

    @staticmethod
    def arguments_in(value: Value) -> frozenset[str]:
        """
        :param value: A value.
        :return: The names of the unit's parameters whose own argument it may be.
        """
        return frozenset(
            reference.origin.name
            for reference in value.references
            if isinstance(reference.origin, ArgumentOrigin) and not reference.is_within
        )

    def note_possible_raise(self, name: str, node: ast.AST) -> None:
        """
        Record an exception a step ends in for some values.

        :param name: The exception's dotted path.
        :param node: The step.
        """
        self.note(
            ExceptionRaised(DefinitionPlace(name), is_exact=False),
            node,
            Certainty.resting_on((), (OpenReason.DEPENDS_ON_VALUE,)),
        )

    # %%% objects

    def each_way[Alternative](
        self, alternatives: Iterable[Alternative]
    ) -> Iterator[Alternative]:
        """
        Go through what a step may be about, one of which it is when the code runs: what
        comes after the step is reached when it finishes for any.

        :param alternatives: What the step may be about.
        :return: Each, to follow the step for it before taking the next.
        """
        before = self.path
        ends: list[Path] = []
        every = tuple(alternatives)
        for one in every:
            self.path = before.branch(()) if len(every) > 1 else before
            yield one
            ends.append(self.path)
        if ends:
            self.path = before.joined(ends)

    @contextmanager
    def perhaps(self) -> Iterator[None]:
        """
        Follow a step that may be skipped, so what comes after it is reached anyway.
        """
        around = self.path
        self.path = around.branch(())
        yield
        self.path = around.joined([around, self.path])

    @contextmanager
    def skipped_if(self, may_be_skipped: bool) -> Iterator[None]:
        """
        Follow a step that only sometimes is certain to happen.

        :param may_be_skipped: Whether it may be skipped here, as in :meth:`perhaps`.
        """
        with self.perhaps() if may_be_skipped else nullcontext():
            yield

    def created(self, node: ast.AST, purpose: str = "") -> ObjectReference:
        """
        :param node: An expression creating an object.
        :param purpose: What tells it from others the same expression creates.
        :return: That object.
        """
        key = (id(node), purpose)
        return ObjectReference(
            CreatedOrigin(self.sites.setdefault(key, len(self.sites) + 1))
        )

    def put(
        self,
        references: Iterable[ObjectReference],
        attribute: str | None,
        value: Value,
    ) -> None:
        """
        Record that something is put into an object.

        :param references: The objects it may be put into.
        :param attribute: The attribute, ``None`` when it is unknown.
        :param value: What is put there.
        """
        if not self.path.is_reached:
            return
        value = value.decided_by(self.path.deciding).nested_up_to(HELD_DEPTH)
        for reference in references:
            if reference == UNDECIDED_OBJECT:
                continue
            held = self.contents.setdefault(reference.origin, {})
            key = None if reference.is_within else attribute
            known = held.get(key, NOTHING)
            joined = known.joined(value)
            if joined != known:
                held[key] = joined
                self.contents_told.pop(reference.origin, None)
                self.content_changes += 1

    def put_deciding(self, value: Value) -> None:
        """
        Record that what decides whether the program gets here decides what is in an
        object.

        :param value: The object, which is changed here.
        """
        if self.path.deciding:
            self.put(value.references, None, NOTHING)

    def held_in(self, reference: ObjectReference, attribute: str | None) -> Value:
        """
        :param reference: An object.
        :param attribute: One of its attributes, ``None`` for anything it holds.
        :return: What was put there, and objects within it where it was not created
            here.
        """
        told = self.contents_told.setdefault(reference.origin, {})
        question = (reference.is_within, attribute)
        if question not in told:
            told[question] = self.join_contents(reference, attribute)
        return told[question]

    def join_contents(self, reference: ObjectReference, attribute: str | None) -> Value:
        """
        :param reference: An object.
        :param attribute: One of its attributes, ``None`` for anything it holds.
        :return: As :meth:`held_in`.
        """
        held = self.contents.get(reference.origin, {})
        if attribute is None or reference.is_within:
            found = list(held.values())
        else:
            found = [held[key] for key in (attribute, None) if key in held]
        within = Value(references=frozenset((ObjectReference(reference.origin, True),)))
        if not found:
            return within
        joined = found[0].joined(*found[1:])
        if not isinstance(reference.origin, CreatedOrigin) or not any(
            one.shapes or one.references for one in found
        ):
            joined = joined.joined(within)
        if len(joined.references) > 1:
            joined = replace(
                joined,
                reasons=joined.reasons | {OpenReason.SEVERAL_VALUES_STORED},
            )
        return joined

    def reached_through(
        self, references: Iterable[ObjectReference]
    ) -> frozenset[ObjectReference]:
        """
        :param references: Objects.
        :return: Every object held by one of them, at any depth.
        """
        asked = frozenset(references)
        if self.reached_at != self.content_changes:
            self.reached.clear()
            self.sources_reached.clear()
            self.reached_at = self.content_changes
        if asked not in self.reached:
            self.reached[asked] = frozenset(self.follow_references(asked))
        return self.reached[asked]

    def follow_references(
        self, references: frozenset[ObjectReference]
    ) -> set[ObjectReference]:
        """
        :param references: Objects.
        :return: As :meth:`reached_through`.
        """
        found: set[ObjectReference] = set()
        pending = set(origins_of(references))
        followed: set[Origin] = set()
        while pending:
            origin = pending.pop()
            followed.add(origin)
            held = [
                value.references for value in self.contents.get(origin, {}).values()
            ]
            if not (isinstance(origin, CreatedOrigin) and any(held)):
                found.add(ObjectReference(origin, True))
            found.update(*held)
            pending.update(*map(origins_of, held))
            pending -= followed
        return found

    def sources_within(self, value: Value) -> frozenset[ValueSource]:
        """
        :param value: A value.
        :return: What may decide it or anything it holds.
        """
        reached = self.reached_through(value.references)
        if value.references not in self.sources_reached:
            origins = origins_of(value.references) | origins_of(reached)
            self.sources_reached[value.references] = frozenset().union(
                *(
                    held.sources
                    for origin in origins
                    for held in self.contents.get(origin, {}).values()
                )
            )
        return value.sources | self.sources_reached[value.references]

    def give_away(self, values: Iterable[Value]) -> None:
        """
        Record that unknown code got some objects, and may put anything into them.

        :param values: The objects.
        """
        values = list(values)
        sources = frozenset().union(*(self.sources_within(value) for value in values))
        references = {
            reference
            for value in values
            for reference in (
                *value.references,
                *self.reached_through(value.references),
            )
        }
        anything = Value(
            Value.unknown(OpenReason.OUTSIDE_COMMIT).shapes,
            frozenset((UNDECIDED_OBJECT,)),
            sources,
        )
        self.put(references, None, anything)

    def passed(self, value: Value) -> PassedValue:
        """
        :param value: An argument.
        :return: What a unit it is passed to can do with it, as its caller sees it.
        """
        return PassedValue(
            value.references,
            self.reached_through(value.references),
            any(
                isinstance(shape, UnknownShape) or self.is_open(shape)
                for shape in value.shapes
            ),
            frozenset(
                shape.name for shape in value.shapes if isinstance(shape, ArgumentShape)
            ),
            value.certainty,
            self.exact_class(value),
        )

    @staticmethod
    def exact_class(value: Value) -> DefinitionPlace | None:
        """
        :param value: An object.
        :return: Its class when this unit creates it, or the class it is, as
            :attr:`PassedValue.exact_class`.
        """
        is_created = value.references and all(
            isinstance(reference.origin, CreatedOrigin) and not reference.is_within
            for reference in value.references
        )
        places = {
            shape.class_place
            if isinstance(shape, ClassShape if not is_created else InstanceShape)
            and shape.is_exact
            else None
            for shape in value.shapes
        }
        place = places.pop() if len(places) == 1 else None
        return None if place is None or place.file is None else place

    def is_open(self, shape: Shape) -> bool:
        """
        :param shape: One thing a value may be.
        :return: Whether what its methods do is unknown.
        """
        return isinstance(shape, InstanceShape) and not self.knowledge.classes.is_known(
            shape.class_place
        )

    # %%% classes of values

    def is_immutable(self, shape: Shape) -> bool:
        """
        :param shape: One thing a value may be.
        :return: Whether nothing can change such an object.
        """
        if isinstance(shape, LibraryShape):
            return self.knowledge.library.has_code(shape.path)
        if isinstance(shape, (FunctionShape, ModuleShape)):
            return True
        if not isinstance(shape, InstanceShape):
            return False
        described = self.knowledge.library.classes.get(shape.class_place.qualified_name)
        return described is not None and described.is_immutable

    def outside_object(self, path: str, holder: Value | None = None) -> Value:
        """
        :param path: The dotted path of something outside the commit.
        :param holder: The object it was read from as an attribute.
        :return: That thing, which is any object unless it is known to be a function.
        """
        if holder is None:
            references = {ObjectReference(ModuleValueOrigin(DefinitionPlace(path)))}
        else:
            references = {
                replace(reference, is_within=True)
                for reference in holder.references
                if not isinstance(reference.origin, CreatedOrigin)
            } or {UNDECIDED_OBJECT}
        return self.settled(
            Value(
                frozenset((LibraryShape(path, receiver=holder),)), frozenset(references)
            )
        )

    def settled(self, value: Value) -> Value:
        """
        :param value: A value.
        :return: The same without references to objects nothing can change.
        """
        if (
            value.references
            and value.shapes
            and all(self.is_immutable(shape) for shape in value.shapes)
        ):
            return replace(value, references=frozenset())
        return value

    def element_shapes(self, shape: Shape) -> Shapes | None:
        """
        :param shape: What a collection is.
        :return: What it gives when iterated over, ``None`` when that is unknown.
        """
        if isinstance(shape, ClassShape):
            return frozenset((InstanceShape(shape.class_place),))
        if not isinstance(shape, InstanceShape):
            return None
        name = shape.class_place.qualified_name
        if name in ("builtins.str", "builtins.bytes", "builtins.range"):
            given = "builtins.str" if name == "builtins.str" else "builtins.int"
            return frozenset((InstanceShape(DefinitionPlace(given)),))
        if name == "builtins.tuple" and shape.arguments:
            return frozenset().union(*shape.arguments)
        return shape.arguments[0] if shape.arguments else None

    @contextmanager
    def within(self, *guards: Guard) -> Iterator[None]:
        """
        Read code with something around it.

        :param guards: What stands around it, innermost first.
        """
        around = self.guards
        self.guards = (*guards, *around)
        yield
        self.guards = around
