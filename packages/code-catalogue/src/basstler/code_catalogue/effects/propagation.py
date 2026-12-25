"""
Carrying what each unit does to the units that call it.
"""

from __future__ import annotations

import heapq
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, replace
from functools import cached_property

from basstler.code_catalogue.effects.analysis import CommitReading
from basstler.code_catalogue.effects.certainty import (
    Assumption,
    Certainty,
    OpenReason,
)
from basstler.code_catalogue.effects.class_table import ClassEntry, UndecidedBase
from basstler.code_catalogue.effects.code_units import CodeUnit
from basstler.code_catalogue.effects.knowledge import CREATED_OBJECT
from basstler.code_catalogue.effects.library import BASE_EXCEPTION, ITERATION_END
from basstler.code_catalogue.effects.observations import (
    Aspect,
    CallEdge,
    Effect,
    ExceptionRaised,
    Gap,
    Guard,
    MethodLookup,
    ObjectChange,
    Observations,
    Occurrence,
    PassedValue,
    SourceRead,
    Spot,
    VariableChange,
)
from basstler.code_catalogue.effects.unit_state import PROVED
from basstler.code_catalogue.effects.values import (
    UNDECIDED_OBJECT,
    ArgumentOrigin,
    CreatedOrigin,
    EnclosingVariableOrigin,
    EnclosingVariableSource,
    ObjectReference,
    UnitKey,
)
from basstler.code_catalogue.references import DefinitionPlace

# %% where a fact comes from


@dataclass(frozen=True, slots=True)
class Evidence:
    """
    Why something is said of a unit.
    """

    spot: Spot
    """
    The step of the unit that does it or calls what does it.
    """

    certainty: Certainty
    """
    How certain it is.
    """

    through: UnitKey | None = None
    """
    The unit that step calls, ``None`` when the step does it itself.
    """

    @property
    def rank(self) -> tuple[object, ...]:
        """
        Its place among the evidence for one fact, the most telling first.
        """
        through = self.through
        return (
            self.certainty.rank,
            through is not None,
            self.certainty.assumptions,
            self.certainty.reasons,
            self.spot.lines.first,
            self.spot.column,
            (
                ("", 0, 0)
                if through is None
                else (through.place.qualified_name, through.line, through.column)
            ),
        )


Fact = Effect | Gap
"""
Something a unit does or leaves open.
"""


@dataclass(frozen=True, eq=False)
class SharedFact:
    """
    A fact held once for all units it is true of, so that it is compared by identity.
    """

    fact: Fact
    """
    The fact.
    """

    is_same_for_callers: bool
    """
    Whether it means the same for every caller, as it names nothing of the unit's own.
    """

    @classmethod
    def from_fact(cls, fact: Fact) -> SharedFact:
        """
        :param fact: A fact.
        :return: The object to hold for it.
        """
        match fact:
            case Gap():
                is_same = (
                    fact.argument is None and fact.reason is not OpenReason.THROWN_IN
                )
            case ObjectChange():
                is_same = cls.is_known_everywhere(fact.changed)
            case SourceRead():
                is_same = not isinstance(fact.source, EnclosingVariableSource) and (
                    fact.holder is None or cls.is_known_everywhere(fact.holder)
                )
            case _:
                is_same = not isinstance(fact, VariableChange)
        return cls(fact, is_same)

    @staticmethod
    def is_known_everywhere(reference: ObjectReference) -> bool:
        """
        :param reference: An object.
        :return: Whether callers know it as the same.
        """
        return reference == CREATED_OBJECT or not isinstance(
            reference.origin, (ArgumentOrigin, CreatedOrigin, EnclosingVariableOrigin)
        )


@dataclass
class SharedFacts:
    """
    Gives out the one object that stands for each fact.
    """

    by_fact: dict[Fact, SharedFact] = field(default_factory=dict)
    """
    The object of each fact so far.
    """

    by_object: dict[tuple[SharedFact, ObjectReference], SharedFact] = field(
        default_factory=dict
    )
    """
    The answers of :meth:`about_object` so far.
    """

    def shared(self, fact: Fact) -> SharedFact:
        """
        :param fact: A fact.
        :return: The object standing for it.
        """
        if fact not in self.by_fact:
            self.by_fact[fact] = SharedFact.from_fact(fact)
        return self.by_fact[fact]

    def about_object(
        self, shared: SharedFact, reference: ObjectReference
    ) -> SharedFact:
        """
        :param shared: A change of an object, or a reading of its field.
        :param reference: Another object.
        :return: The same fact about the other object.
        """
        key = (shared, reference)
        if key not in self.by_object:
            fact = shared.fact
            self.by_object[key] = self.shared(
                replace(fact, changed=reference)
                if isinstance(fact, ObjectChange)
                else replace(fact, holder=reference)
            )
        return self.by_object[key]


@dataclass
class UnitFacts:
    """
    Everything a unit does itself and through what it calls.
    """

    found: dict[SharedFact, Evidence] = field(default_factory=dict)
    """
    The best evidence for each effect and gap.
    """

    assumptions: set[Assumption] = field(default_factory=set)
    """
    What must hold for there to be nothing else.
    """

    def improved(self, fact: SharedFact, evidence: Evidence) -> bool:
        """
        Keep better evidence for a fact.

        :param fact: The fact.
        :param evidence: Evidence for it.
        :return: Whether it is better than what was known.
        """
        known = self.found.get(fact)
        if known is not None and (
            known.certainty.rank < evidence.certainty.rank
            or known.rank <= evidence.rank
        ):
            return False
        self.found[fact] = evidence
        return True


# %% exceptions on their way out


@dataclass(frozen=True)
class LeavingException:
    """
    An exception that gets past something.
    """

    raised: ExceptionRaised
    """
    The exception outside.
    """

    certainty: Certainty
    """
    How certain it is to get there.
    """


@dataclass(frozen=True)
class GuardedExit:
    """
    Decides which exceptions get past what stands around a step.
    """

    reading: CommitReading
    """
    What knows the classes.
    """

    def exception_leaving(
        self, raised: ExceptionRaised, certainty: Certainty, guards: tuple[Guard, ...]
    ) -> LeavingException | None:
        """
        :param raised: An exception.
        :param certainty: How certain it is to be raised.
        :param guards: What stands around the step.
        :return: What leaves, ``None`` when nothing does.
        """
        for guard in guards:
            if guard.ends_suspended_unit:
                raised = self.leaving_suspended_unit(raised)
                continue
            passing = self.past_handlers(raised, guard)
            if passing is None:
                return None
            certainty = certainty.combined_with(passing)
        return LeavingException(raised, certainty)

    def leaving_suspended_unit(self, raised: ExceptionRaised) -> ExceptionRaised:
        """
        :param raised: An exception in a generator or coroutine.
        :return: What it is outside.
        """
        is_replaced = self.reading.classes.is_subclass(
            raised.class_place, DefinitionPlace(ITERATION_END)
        )
        return (
            ExceptionRaised(DefinitionPlace("builtins.RuntimeError"))
            if is_replaced
            else raised
        )

    def past_handlers(self, raised: ExceptionRaised, guard: Guard) -> Certainty | None:
        """
        :param raised: An exception.
        :param guard: One thing around the step.
        :return: How certain it is to get past, ``None`` when it does not.
        """
        reasons = {OpenReason.MAY_BE_DISCARDED} if guard.may_discard else set()
        assumed = (Assumption.BRANCHES_ARE_TAKEN,) if guard.may_replace else ()
        classes = self.reading.classes
        for handler in guard.handlers:
            if handler.caught is None:
                reasons.add(OpenReason.UNDECIDED_HANDLER)
                continue
            matches = [
                classes.is_subclass(raised.class_place, caught)
                for caught in handler.caught
            ]
            if True in matches:
                if not handler.raises_again:
                    return None
                return Certainty.resting_on((Assumption.BRANCHES_ARE_TAKEN,), reasons)
            is_partly = not raised.is_exact and any(
                classes.is_subclass(caught, raised.class_place) is not False
                for caught in handler.caught
            )
            if None in matches or is_partly:
                reasons.add(OpenReason.UNDECIDED_HANDLER)
        return Certainty.resting_on(assumed, reasons)

    @staticmethod
    def gap_leaving(gap: Gap, guards: tuple[Guard, ...]) -> Gap | None:
        """
        :param gap: Something left open.
        :param guards: What stands around the step.
        :return: What it leaves open outside them, ``None`` when nothing.
        """
        deciding = (
            next(
                (
                    handler
                    for handler in guard.handlers
                    if handler.raises_again
                    or DefinitionPlace(BASE_EXCEPTION) in (handler.caught or ())
                ),
                None,
            )
            for guard in guards
        )
        catches_all = any(
            handler is not None and not handler.raises_again for handler in deciding
        )
        if not catches_all or Aspect.RAISES not in gap.aspects:
            return gap
        aspects = gap.aspects - {Aspect.RAISES}
        return replace(gap, aspects=aspects) if aspects else None


# %% from a callee to its caller


@dataclass(frozen=True)
class CalledFrom:
    """
    One call, which turns what the called unit does into what its caller does.
    """

    caller: UnitKey
    """
    The caller.
    """

    edge: CallEdge
    """
    The call.
    """

    occurrence: Occurrence
    """
    How it comes to happen.
    """

    leaving: GuardedExit
    """
    What decides which exceptions get out.
    """

    shared_facts: SharedFacts
    """
    What gives out the object of each fact.
    """

    arguments: Mapping[str, PassedValue]
    """
    What each parameter receives.
    """

    variables: Mapping[str, PassedValue]
    """
    What each variable of the caller holds.
    """

    def references(
        self, reference: ObjectReference
    ) -> Iterator[tuple[ObjectReference, Certainty]]:
        """
        :param reference: An object as the called unit knows it.
        :return: Each object it may be for the caller, and how certain it is that one.
        """
        origin = reference.origin
        passed = None
        if isinstance(origin, ArgumentOrigin):
            passed = self.arguments.get(origin.name)
        elif isinstance(origin, EnclosingVariableOrigin) and origin.unit == self.caller:
            passed = self.variables.get(origin.name)
        else:
            yield reference, PROVED
            return
        if passed is None:
            yield UNDECIDED_OBJECT, PROVED
            return
        certainty = passed.certainty_within if reference.is_within else passed.certainty
        for one in passed.held if reference.is_within else passed.references:
            yield one, certainty

    def translated(self, shared: SharedFact) -> Iterator[tuple[SharedFact, Certainty]]:
        """
        :param shared: Something the called unit does, which means something else for the
            caller.
        :return: What the caller does by calling it, and how certain that makes it.
        """
        fact = shared.fact
        if isinstance(fact, Gap):
            for gap in self.translated_gap(fact):
                yield self.shared_facts.shared(gap), PROVED
        elif isinstance(fact, ObjectChange):
            for reference, certainty in self.references(fact.changed):
                if not isinstance(reference.origin, CreatedOrigin):
                    yield self.shared_facts.about_object(shared, reference), certainty
        elif isinstance(fact, SourceRead):
            yield from self.translated_read(shared, fact)
        elif not (
            isinstance(fact, VariableChange)
            and isinstance(fact.variable, EnclosingVariableOrigin)
            and fact.variable.unit == self.caller
        ):
            yield shared, PROVED

    def translated_read(
        self, shared: SharedFact, fact: SourceRead
    ) -> Iterator[tuple[SharedFact, Certainty]]:
        """
        :param shared: Something the called unit reads.
        :param fact: The same.
        :return: As :meth:`translated`.
        """
        source = fact.source
        if isinstance(source, EnclosingVariableSource) and source.unit == self.caller:
            return
        if fact.holder is None:
            yield shared, PROVED
            return
        for reference, certainty in self.references(fact.holder):
            holder = (
                CREATED_OBJECT
                if isinstance(reference.origin, CreatedOrigin)
                else reference
            )
            yield self.shared_facts.about_object(shared, holder), certainty

    def translated_gap(self, gap: Gap) -> Iterator[Gap]:
        """
        :param gap: Something the called unit leaves open.
        :return: What of it stays open for the caller.
        """
        if gap.reason is OpenReason.THROWN_IN:
            return
        if gap.argument is None:
            yield gap
            return
        passed = self.arguments.get(gap.argument, PassedValue())
        for name in passed.parameters:
            yield replace(gap, argument=name)
        if passed.is_open:
            yield replace(gap, argument=None)

    def facts(
        self, shared: SharedFact, evidence: Evidence
    ) -> Iterator[tuple[SharedFact, Evidence]]:
        """
        :param shared: Something the called unit does.
        :param evidence: The evidence for it.
        :return: What the caller does by calling it, with the evidence.
        """
        fact = shared.fact
        certainty = evidence.certainty.combined_with(self.occurrence.certainty)
        guards = self.occurrence.guards
        if isinstance(fact, ExceptionRaised) and guards:
            left = self.leaving.exception_leaving(fact, certainty, guards)
            if left is None:
                return
            certainty = left.certainty
            shared = self.shared_facts.shared(left.raised)
        if isinstance(fact, Gap) and guards:
            fact = self.leaving.gap_leaving(fact, guards)
            if fact is None:
                return
            shared = self.shared_facts.shared(fact)
        if shared.is_same_for_callers:
            yield shared, Evidence(self.occurrence.spot, certainty, self.edge.callee)
            return
        for one, added in self.translated(shared):
            yield (
                one,
                Evidence(
                    self.occurrence.spot,
                    certainty.combined_with(added),
                    self.edge.callee,
                ),
            )


# %% the whole commit


@dataclass(frozen=True, slots=True)
class FollowedUnit:
    """
    A unit, and the class of the object it is called on where callers know it.
    """

    key: UnitKey
    """
    The unit.
    """

    object_class: DefinitionPlace | None = None
    """
    The class the object is surely created from, ``None`` for an object of any class.
    """


@dataclass(frozen=True)
class ObjectCalls:
    """
    Tells which calls a method makes when the class of its object is known.
    """

    reading: CommitReading
    """
    What each unit does alone.
    """

    def is_on_own_object(self, caller: UnitKey, edge: CallEdge) -> bool:
        """
        :param caller: A unit.
        :param edge: A call it makes.
        :return: Whether it calls a method on the object it was itself called on.
        """
        own = self.reading.units[caller].receiver_name
        passed = self.passed_object(edge)
        return (
            own is not None
            and passed is not None
            and passed.references == {ObjectReference(ArgumentOrigin(own))}
        )

    def passed_object(self, edge: CallEdge) -> PassedValue | None:
        """
        :param edge: A call.
        :return: The object the method is called on, ``None`` for another function.
        """
        name = self.reading.units[edge.callee].receiver_name
        return None if name is None else dict(edge.arguments).get(name)

    @cached_property
    def deciding(self) -> frozenset[UnitKey]:
        """
        The methods whose object decides what they call, at any depth.
        """
        callers: dict[UnitKey, list[UnitKey]] = {}
        pending: list[UnitKey] = []
        for key, observed in self.reading.observed.items():
            for edge, _guards in observed.calls:
                if self.is_on_own_object(key, edge):
                    callers.setdefault(edge.callee, []).append(key)
                    pending += [] if edge.lookup is None else [key]
                elif edge.lookup is not None and edge.lookup.is_of_new_object:
                    pending.append(key)
        found: set[UnitKey] = set()
        while pending:
            key = pending.pop()
            if key not in found:
                found.add(key)
                pending += callers.get(key, ())
        return frozenset(found)

    def may_run(
        self, object_class: DefinitionPlace, lookup: MethodLookup, callee: CodeUnit
    ) -> bool:
        """
        :param object_class: A class of the commit.
        :param lookup: How one of its objects looks for a method.
        :param callee: A method of that name.
        :return: Whether it may find that one.
        """
        order = self.reading.classes.lookup_order(object_class)
        if lookup.after is not None:
            places = [
                base.place if isinstance(base, ClassEntry) else None for base in order
            ]
            if lookup.after not in places:
                return True
            order = order[places.index(lookup.after) + 1 :]
        for base in order:
            if isinstance(base, UndecidedBase):
                return True
            if isinstance(base, ClassEntry) and lookup.name in base.body_names:
                is_function = lookup.name in base.functions
                is_decided = is_function and lookup.name not in base.undecided_names
                return not is_decided or base.place == callee.class_place
        return lookup.after is None and not lookup.is_of_new_object

    def called(self, caller: FollowedUnit, edge: CallEdge) -> FollowedUnit | None:
        """
        :param caller: A unit.
        :param edge: A call it makes for some object.
        :return: What it calls, ``None`` when an object of the known class makes it call
            another method instead.
        """
        passed = self.passed_object(edge)
        lookup = edge.lookup
        is_of_own_class = self.is_on_own_object(caller.key, edge) or (
            lookup is not None and lookup.is_of_new_object
        )
        object_class = None if passed is None else passed.exact_class
        if is_of_own_class:
            object_class = caller.object_class
        if (
            is_of_own_class
            and object_class is not None
            and lookup is not None
            and not self.may_run(object_class, lookup, self.reading.units[edge.callee])
        ):
            return None
        return FollowedUnit(
            edge.callee, object_class if edge.callee in self.deciding else None
        )


@dataclass
class CommitFacts:
    """
    What every unit of a commit does, itself and through what it calls.
    """

    reading: CommitReading
    """
    What each unit does alone.
    """

    shared_facts: SharedFacts = field(default_factory=SharedFacts)
    """
    What gives out the object of each fact.
    """

    facts: dict[UnitKey, UnitFacts] = field(default_factory=dict)
    """
    What each unit does.
    """

    @classmethod
    def from_reading(cls, reading: CommitReading) -> CommitFacts:
        """
        :param reading: The finished reading of a commit.
        :return: Its facts.
        """
        found = cls(reading)
        found.carry()
        return found

    def carry(self) -> None:
        """
        Carry every fact to every caller.
        """
        leaving = GuardedExit(self.reading)
        object_calls = ObjectCalls(self.reading)
        callers: dict[FollowedUnit, list[tuple[FollowedUnit, CalledFrom]]] = {}
        callees: dict[FollowedUnit, list[FollowedUnit]] = {}
        every: dict[FollowedUnit, UnitFacts] = {}
        waiting = [FollowedUnit(key) for key in self.reading.observed]
        while waiting:
            unit = waiting.pop()
            if unit in every:
                continue
            observed = self.reading.observed[unit.key]
            every[unit] = self.own_facts(observed, leaving)
            callees[unit] = []
            for (edge, _guards), occurrence in observed.calls.items():
                called = object_calls.called(unit, edge)
                if called is None:
                    continue
                waiting.append(called)
                callees[unit].append(called)
                call = self.called_from(unit.key, edge, occurrence, leaving)
                callers.setdefault(called, []).append((unit, call))
        self.facts = {key: every[FollowedUnit(key)] for key in self.reading.observed}
        order = {
            unit: number for number, unit in enumerate(self.callees_first(callees))
        }
        keys = list(order)
        changed = {key: dict.fromkeys(every[key].found) for key in keys}
        pending = list(range(len(keys)))
        while pending:
            key = keys[heapq.heappop(pending)]
            news = changed.pop(key, None)
            if news is None:
                continue
            facts = every[key]
            for caller, call in callers.get(key, ()):
                known = every[caller]
                missing = facts.assumptions - known.assumptions
                known.assumptions |= missing
                better = [
                    fact
                    for one in list(news)
                    for fact, evidence in call.facts(one, facts.found[one])
                    if known.improved(fact, evidence)
                ]
                if not (better or missing):
                    continue
                if caller not in changed:
                    changed[caller] = {}
                    heapq.heappush(pending, order[caller])
                changed[caller] |= dict.fromkeys(better)
        for key, observed in self.reading.observed_for_some_callers.items():
            self.add_for_some_callers(key, observed, leaving)

    def called_from(
        self,
        caller: UnitKey,
        edge: CallEdge,
        occurrence: Occurrence,
        leaving: GuardedExit,
    ) -> CalledFrom:
        """
        :param caller: A unit.
        :param edge: A call it makes.
        :param occurrence: How it comes to make it.
        :param leaving: What decides which exceptions get out.
        :return: What turns the facts of the called unit into the caller's.
        """
        return CalledFrom(
            caller,
            edge,
            occurrence,
            leaving,
            self.shared_facts,
            dict(edge.arguments),
            dict(edge.variables),
        )

    def add_for_some_callers(
        self, key: UnitKey, observed: Observations, leaving: GuardedExit
    ) -> None:
        """
        Add what a unit does only when some of its callers call it.

        :param key: The unit.
        :param observed: What it does then.
        :param leaving: What decides which exceptions get out.
        """
        facts = self.facts[key]
        for fact, evidence in self.own_facts(observed, leaving).found.items():
            facts.improved(fact, evidence)
        for (edge, guards), occurrence in observed.calls.items():
            call = self.called_from(key, edge, occurrence, leaving)
            called = self.facts[edge.callee]
            for one, known in list(called.found.items()):
                for fact, evidence in call.facts(one, known):
                    facts.improved(fact, evidence)
            Observations.keep(
                self.reading.observed[key].calls, (edge, guards), occurrence
            )

    @staticmethod
    def callees_first(
        callees: Mapping[FollowedUnit, list[FollowedUnit]],
    ) -> Iterator[FollowedUnit]:
        """
        :param callees: What each unit calls.
        :return: Every unit, after the units it calls where they do not call it too.
        """
        done: set[FollowedUnit] = set()
        for start in callees:
            pending = [(start, False)]
            while pending:
                key, is_finished = pending.pop()
                if is_finished:
                    yield key
                    continue
                if key in done:
                    continue
                done.add(key)
                pending.append((key, True))
                pending.extend(
                    (callee, False) for callee in callees[key] if callee not in done
                )

    def own_facts(self, observed: Observations, leaving: GuardedExit) -> UnitFacts:
        """
        :param observed: What reading a unit alone found.
        :param leaving: What decides which exceptions get out.
        :return: What it does itself.
        """
        facts = UnitFacts(assumptions=set(observed.assumptions))
        for (effect, guards), occurrence in observed.effects.items():
            certainty = occurrence.certainty
            if isinstance(effect, ExceptionRaised):
                left_with = leaving.exception_leaving(effect, certainty, guards)
                if left_with is None:
                    continue
                effect, certainty = left_with.raised, left_with.certainty
            is_own = isinstance(effect, ObjectChange) and isinstance(
                effect.changed.origin, CreatedOrigin
            )
            if not is_own:
                facts.improved(
                    self.shared_facts.shared(effect),
                    Evidence(occurrence.spot, certainty),
                )
        for (gap, guards), occurrence in observed.gaps.items():
            left = leaving.gap_leaving(gap, guards)
            if left is not None:
                facts.improved(
                    self.shared_facts.shared(left),
                    Evidence(occurrence.spot, occurrence.certainty),
                )
        return facts
