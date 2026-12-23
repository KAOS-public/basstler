"""
Conditions on what a function does, each true, false or undecided for a function, and
how they combine into EQL conditions.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from functools import cached_property

from krrood.entity_query_language.core.base_expressions import SymbolicExpression
from krrood.entity_query_language.core.variable import Variable
from krrood.entity_query_language.factories import and_, not_, or_
from krrood.entity_query_language.predicate import symbolic_function

from basstler.class_property import classproperty
from basstler.code_catalogue.definitions import StaticTruth
from basstler.code_catalogue.effects.certainty import CertaintyLevel
from basstler.code_catalogue.effects.facts import (
    EvidenceRecord,
    FactsOfCommit,
    FunctionFacts,
)
from basstler.code_catalogue.effects.observations import (
    Aspect,
    Effect,
    ExceptionRaised,
    Gap,
)
from basstler.code_catalogue.effects.propagation import Evidence
from basstler.code_catalogue.effects.values import UnitKey
from basstler.code_catalogue.references import DefinitionPlace
from basstler.code_questions.exceptions import FunctionNotInCommit
from basstler.code_questions.subjects import AffectedThing, Subject

# %% the judgement on one function


@dataclass(frozen=True)
class Ground:
    """
    Something a function does or leaves open that decides a condition.
    """

    description: str
    """
    What it is, in words.
    """

    evidence: EvidenceRecord | None = None
    """
    Where it is, ``None`` when it is no single step.
    """

    is_likely: bool = True
    """
    Whether nothing suggests that a step left open is about something else.
    """

    @property
    def text(self) -> str:
        """
        What it is, where, and how certain.
        """
        if self.evidence is None:
            return self.description
        through = self.evidence.through
        certainty = self.evidence.certainty
        resting = ", ".join((*certainty.reasons, *certainty.assumptions))
        return (
            f"{self.description} at line {self.evidence.lines.first}: "
            f"{self.evidence.source}"
            + ("" if through is None else f"  [through {through.qualified_name}]")
            + f"  ({certainty.level}{f': {resting}' if resting else ''})"
        )


@dataclass(frozen=True)
class Judgement:
    """
    Whether a condition holds for one function.
    """

    truth: StaticTruth
    """
    Whether it holds.
    """

    grounds: tuple[Ground, ...] = ()
    """
    What makes it hold or leaves it open, the most telling first.
    """


NEVER = Judgement(StaticTruth.NO)
"""
The judgement on a function doing nothing of what a condition asks.
"""

# %% combining


class Condition(ABC):
    """
    Something true, false or undecided for each function.

    It becomes two EQL conditions, as undecided is neither true nor false: what it surely
    holds for and what it may hold for.
    """

    @abstractmethod
    def surely(self, function: Variable[FunctionFacts]) -> SymbolicExpression:
        """
        :param function: The function asked about.
        :return: The EQL condition that it holds.
        """

    @abstractmethod
    def possibly(self, function: Variable[FunctionFacts]) -> SymbolicExpression:
        """
        :param function: The function asked about.
        :return: The EQL condition that the source does not exclude that it holds.
        """

    @property
    @abstractmethod
    def parts(self) -> tuple[FunctionCondition, ...]:
        """
        The conditions it is made of.
        """

    def undecided(self, function: Variable[FunctionFacts]) -> SymbolicExpression:
        """
        :param function: The function asked about.
        :return: The EQL condition that the source does not decide it.
        """
        return and_(self.possibly(function), not_(self.surely(function)))


@dataclass(frozen=True)
class Negation(Condition):
    """
    True where another condition is false; undecided where that one is.
    """

    negated: Condition
    """
    The other condition.
    """

    def surely(self, function: Variable[FunctionFacts]) -> SymbolicExpression:
        return not_(self.negated.possibly(function))

    def possibly(self, function: Variable[FunctionFacts]) -> SymbolicExpression:
        return not_(self.negated.surely(function))

    @property
    def parts(self) -> tuple[FunctionCondition, ...]:
        return self.negated.parts


@dataclass(frozen=True)
class Combination(Condition, ABC):
    """
    Several conditions joined.
    """

    conditions: tuple[Condition, ...]
    """
    The conditions.
    """

    @property
    def parts(self) -> tuple[FunctionCondition, ...]:
        return tuple(part for one in self.conditions for part in one.parts)


class Conjunction(Combination):
    """
    True where all of its conditions are.
    """

    def surely(self, function: Variable[FunctionFacts]) -> SymbolicExpression:
        return and_(*(one.surely(function) for one in self.conditions))

    def possibly(self, function: Variable[FunctionFacts]) -> SymbolicExpression:
        return and_(*(one.possibly(function) for one in self.conditions))


class Disjunction(Combination):
    """
    True where any of its conditions is.
    """

    def surely(self, function: Variable[FunctionFacts]) -> SymbolicExpression:
        return or_(*(one.surely(function) for one in self.conditions))

    def possibly(self, function: Variable[FunctionFacts]) -> SymbolicExpression:
        return or_(*(one.possibly(function) for one in self.conditions))


# %% one condition


@dataclass(frozen=True, eq=False)
class FunctionCondition(Condition, ABC):
    """
    One thing a function may do, written as a word with what it is about in brackets.

    Every subclass can be written in a question as soon as it is defined.
    """

    commit: FactsOfCommit
    """
    What the functions of the commit do.
    """

    text: str
    """
    What is between the brackets.
    """

    judgements: dict[UnitKey, Judgement] = field(
        default_factory=dict, init=False, repr=False
    )
    """
    The judgements so far.
    """

    @classproperty
    @abstractmethod
    def word(cls) -> str:
        """
        The word it is written with.
        """

    @classproperty
    @abstractmethod
    def about(cls) -> str:
        """
        What is written between the brackets.
        """

    @classproperty
    def meaning(cls) -> str:
        """
        What it asks, in words.
        """
        return cls.__doc__.strip()

    @abstractmethod
    def judged(self, function: FunctionFacts) -> Judgement:
        """
        :param function: A function.
        :return: Whether the condition holds for it.
        """

    @classmethod
    def kinds(cls) -> Iterator[type[FunctionCondition]]:
        """
        :return: Every condition that can be written.
        """
        for kind in cls.__subclasses__():
            if not kind.__abstractmethods__:
                yield kind
            yield from kind.kinds()

    def judgement(self, function: FunctionFacts) -> Judgement:
        """
        :param function: A function.
        :return: As :meth:`judged`, worked out once.
        """
        if function.key not in self.judgements:
            self.judgements[function.key] = self.judged(function)
        return self.judgements[function.key]

    @staticmethod
    @symbolic_function
    def has_truth(
        condition: FunctionCondition, function: FunctionFacts, truth: StaticTruth
    ) -> bool:
        """
        :param condition: A condition.
        :param function: A function.
        :param truth: Whether it may hold.
        :return: Whether that is the judgement on the function.
        """
        return condition.judgement(function).truth is truth

    def surely(self, function: Variable[FunctionFacts]) -> SymbolicExpression:
        return self.has_truth(self, function, StaticTruth.YES)

    def possibly(self, function: Variable[FunctionFacts]) -> SymbolicExpression:
        return not_(self.has_truth(self, function, StaticTruth.NO))

    @property
    def parts(self) -> tuple[FunctionCondition, ...]:
        return (self,)

    @property
    def limit(self) -> str | None:
        """
        What the condition does not look at that a reader may expect, ``None`` without
        such a thing.
        """
        return None


@dataclass(frozen=True, eq=False)
class Within(FunctionCondition):
    """
    The function is the one named, or is in the module or class named.
    """

    @classproperty
    def word(cls) -> str:
        return "within"

    @classproperty
    def about(cls) -> str:
        return "name"

    def judged(self, function: FunctionFacts) -> Judgement:
        name = f"{function.key.place.qualified_name}."
        return Judgement(StaticTruth.YES) if name.startswith(f"{self.text}.") else NEVER


# %% conditions on what a function does


@dataclass(frozen=True, eq=False)
class AspectCondition(FunctionCondition, ABC):
    """
    A condition some aspect of a function decides, so steps left open may too.
    """

    @classproperty
    @abstractmethod
    def aspect(cls) -> Aspect:
        """
        That aspect.
        """

    def concluded(
        self, sure: Iterable[Ground], open_facts: Iterable[Ground], one: FunctionFacts
    ) -> Judgement:
        """
        :param sure: What makes the condition hold.
        :param open_facts: What may make it hold.
        :param one: The function.
        :return: The judgement, where steps left open count too.
        """
        sure = tuple(sure)
        if sure:
            return Judgement(StaticTruth.YES, sure)
        grounds = (
            *open_facts,
            *(
                self.open_ground(gap, evidence, one)
                for gap, evidence in one.gaps.items()
                if self.aspect in gap.aspects and self.may_be_met_by(gap, evidence)
            ),
        )
        if not grounds:
            return NEVER
        return Judgement(
            StaticTruth.UNKNOWN,
            tuple(sorted(grounds, key=lambda ground: not ground.is_likely)),
        )

    def may_be_met_by(self, gap: Gap, evidence: Evidence) -> bool:
        """
        :param gap: A step left open in the condition's aspect.
        :param evidence: Where it is.
        :return: Whether what it does may meet the condition.
        """
        return True

    def open_ground(self, gap: Gap, evidence: Evidence, one: FunctionFacts) -> Ground:
        """
        :param gap: A step left open.
        :param evidence: Where it is.
        :param one: The function.
        :return: It as a ground.
        """
        called = (
            "a step" if gap.called_name is None else f"the call of {gap.called_name}"
        )
        return Ground(f"{called} is open", self.record_of(evidence, one))

    @staticmethod
    def record_of(evidence: Evidence, one: FunctionFacts) -> EvidenceRecord:
        """
        :param evidence: Evidence for something a function does.
        :param one: The function.
        :return: It as written out.
        """
        return one.evidence_record(evidence.spot, evidence.certainty, evidence.through)


@dataclass(frozen=True, eq=False)
class EffectCondition(AspectCondition, ABC):
    """
    A condition met by single things a function reads, changes or raises.
    """

    @abstractmethod
    def met_by(self, effect: Effect, function: FunctionFacts) -> StaticTruth:
        """
        :param effect: Something the function does, in the condition's aspect.
        :param function: The function.
        :return: Whether it is what is asked for.
        """

    def judged(self, function: FunctionFacts) -> Judgement:
        sure: list[Ground] = []
        open_facts: list[Ground] = []
        for effect, evidence in function.effects.items():
            if effect.aspect is not self.aspect:
                continue
            truth = self.met_by(effect, function)
            if truth is StaticTruth.NO:
                continue
            is_sure = (
                truth is StaticTruth.YES
                and evidence.certainty.level is not CertaintyLevel.UNKNOWN
            )
            (sure if is_sure else open_facts).append(
                Ground(
                    f"{self.word} {effect.description}",
                    self.record_of(evidence, function),
                )
            )
        return self.concluded(sure, open_facts, function)


@dataclass(frozen=True, eq=False)
class SubjectCondition(EffectCondition, ABC):
    """
    A condition on what a function reads or changes.
    """

    @classproperty
    def about(cls) -> str:
        return "what"

    @cached_property
    def subject(self) -> Subject:
        """
        What is asked about.
        """
        return Subject.from_text(self.text)

    def met_by(self, effect: Effect, function: FunctionFacts) -> StaticTruth:
        return self.subject.covers(AffectedThing.from_effect(effect), function)


class Reads(SubjectCondition):
    """
    The function, or something it calls, can read it.
    """

    @classproperty
    def word(cls) -> str:
        return "reads"

    @classproperty
    def aspect(cls) -> Aspect:
        return Aspect.READS


class Changes(SubjectCondition):
    """
    The function, or something it calls, can change it.
    """

    @classproperty
    def word(cls) -> str:
        return "changes"

    @classproperty
    def aspect(cls) -> Aspect:
        return Aspect.CHANGES


class Raises(EffectCondition):
    """
    An exception of the class named, or of one inheriting from it, can leave the function.
    """

    @classproperty
    def word(cls) -> str:
        return "raises"

    @classproperty
    def about(cls) -> str:
        return "exception class"

    @classproperty
    def aspect(cls) -> Aspect:
        return Aspect.RAISES

    @cached_property
    def class_places(self) -> tuple[DefinitionPlace, ...]:
        """
        The classes of that name.

        :raises FunctionNotInCommit: If neither the commit nor the library description
            has one.
        """
        classes = self.commit.reading.classes
        if self.text == "anything":
            return (DefinitionPlace("builtins.BaseException"),)
        outside = tuple(
            place
            for place in map(DefinitionPlace, (self.text, f"builtins.{self.text}"))
            if classes.is_known(place)
        )
        found = (*classes.places_by_name.get(self.text, ()), *outside)
        if found:
            return found
        raise FunctionNotInCommit.from_names(self.text, classes.places_by_name)

    def met_by(self, effect: Effect, function: FunctionFacts) -> StaticTruth:
        if not isinstance(effect, ExceptionRaised):
            return StaticTruth.NO
        classes = self.commit.reading.classes
        raised = effect.class_place
        answers = {classes.is_subclass(raised, place) for place in self.class_places}
        if True in answers:
            return StaticTruth.YES
        may_be_subclass = not effect.is_exact and any(
            classes.is_subclass(place, raised) is not False
            for place in self.class_places
        )
        return (
            StaticTruth.UNKNOWN
            if None in answers or may_be_subclass
            else StaticTruth.NO
        )


# %% conditions on calls


@dataclass(frozen=True, eq=False)
class CallCondition(AspectCondition, ABC):
    """
    A condition on what a function comes to call.
    """

    @classproperty
    def about(cls) -> str:
        return "function"

    @classproperty
    def aspect(cls) -> Aspect:
        return Aspect.CALLS

    @classproperty
    @abstractmethod
    def is_direct(cls) -> bool:
        """
        Whether only calls the function makes itself count.
        """

    @cached_property
    def targets(self) -> tuple[UnitKey | str, ...]:
        """
        The functions of that name.

        :raises FunctionNotInCommit: If the commit neither defines nor calls one.
        """
        paths = self.commit.call_paths
        found = paths.named(self.text)
        if found:
            return found
        raise FunctionNotInCommit.from_names(
            self.text, (key.place.qualified_name for key in self.commit.functions)
        )

    @cached_property
    def callers(self) -> dict[UnitKey, Evidence]:
        """
        Every function that comes to call it.
        """
        return self.commit.call_paths.reaching(self.targets, self.is_direct)

    def judged(self, function: FunctionFacts) -> Judgement:
        evidence = self.callers.get(function.key)
        if evidence is None:
            return self.concluded((), (), function)
        found = (
            Ground(f"{self.word} {self.text}", self.record_of(evidence, function)),
        )
        if evidence.certainty.level is CertaintyLevel.UNKNOWN:
            return self.concluded((), found, function)
        return self.concluded(found, (), function)

    @property
    def is_outside(self) -> bool:
        """
        Whether the commit does not define what is called.
        """
        return all(isinstance(target, str) for target in self.targets)

    def may_be_met_by(self, gap: Gap, evidence: Evidence) -> bool:
        if self.is_direct and evidence.through is not None:
            return False
        return gap.may_call_back or self.is_outside

    def open_ground(self, gap: Gap, evidence: Evidence, one: FunctionFacts) -> Ground:
        ground = super().open_ground(gap, evidence, one)
        last_name = self.text.rpartition(".")[2]
        called = gap.called_name
        return Ground(
            ground.description,
            ground.evidence,
            called is not None and called.rpartition(".")[2] == last_name,
        )

    @property
    def limit(self) -> str | None:
        if not self.is_outside:
            return None
        return (
            f"{self.text} is not in the commit: only the commit's own calls of it are "
            f"followed, not those other code outside the commit makes"
        )


class Calls(CallCondition):
    """
    The function can call it itself.
    """

    @classproperty
    def word(cls) -> str:
        return "calls"

    @classproperty
    def is_direct(cls) -> bool:
        return True


class Reaches(CallCondition):
    """
    The function can call it itself or through what it calls.
    """

    @classproperty
    def word(cls) -> str:
        return "reaches"

    @classproperty
    def is_direct(cls) -> bool:
        return False


# %% conditions on the result


class ResultFrom(FunctionCondition):
    """
    It can decide what the function returns or yields.
    """

    @classproperty
    def word(cls) -> str:
        return "result_from"

    @classproperty
    def about(cls) -> str:
        return "what"

    @cached_property
    def subject(self) -> Subject:
        """
        What is asked about.
        """
        return Subject.from_text(self.text)

    def judged(self, function: FunctionFacts) -> Judgement:
        found = {
            truth: tuple(
                Ground(f"its result may come from {source.description}")
                for source in function.result_sources
                if self.subject.covers(AffectedThing.from_source(source), function)
                is truth
            )
            for truth in (StaticTruth.YES, StaticTruth.UNKNOWN)
        }
        if found[StaticTruth.YES]:
            return Judgement(StaticTruth.YES, found[StaticTruth.YES])
        if found[StaticTruth.UNKNOWN] or function.result_is_open:
            grounds = (
                *found[StaticTruth.UNKNOWN],
                Ground("something unknown may decide its result"),
            )
            return Judgement(StaticTruth.UNKNOWN, grounds)
        return NEVER
