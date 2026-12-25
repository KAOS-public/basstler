"""
How certain a fact about what a function does is, and what it rests on.
"""

from __future__ import annotations

from collections.abc import Iterable
from enum import StrEnum
from functools import cache, cached_property

from basstler.json_model import ValidatedJSONModel

# %% what a fact rests on


class CertaintyLevel(StrEnum):
    """
    How certain a fact is.
    """

    PROVED = "proved"
    """
    It happens in every run in which no earlier step raises, as long as no name or method
    it uses is replaced while the program runs.
    """

    ASSUMED = "assumed"
    """
    It holds if every assumption named with it does.
    """

    UNKNOWN = "unknown"
    """
    The source does not decide it; the reason is named with it.
    """


class Assumption(StrEnum):
    """
    Something the source does not prove and a fact may rest on.
    """

    ANNOTATIONS_HOLD = "annotations hold"
    """
    A value is an instance of the type it is annotated with, and a method is only called
    on an instance of its class.
    """

    SUBCLASSES_ARE_KNOWN = "subclasses are known"
    """
    No class overrides the method except those the source shows to inherit from it.
    """

    ASSIGNMENTS_ARE_KNOWN = "assignments are known"
    """
    An attribute without an annotation holds only what the commit is seen to assign.
    """

    LIBRARY_IS_DESCRIBED = "library is described"
    """
    A function of the standard library does what basstler's description of it says.
    """

    OPERATIONS_ARE_PLAIN = "operations are plain"
    """
    An operator, loop, conversion, comparison or attribute access on a value of unknown
    class, a field a generated ``__eq__`` compares included, runs no code that calls,
    changes, raises or reads anything of its own.
    """

    BRANCHES_ARE_TAKEN = "branches are taken"
    """
    Every condition on the way there can turn out so that the program gets there.
    """

    NO_FAULTS = "no faults"
    """
    No step fails for a wrong type, a missing name or attribute, a lack of memory or an
    interruption, each of which almost any step can raise.
    """


class OpenReason(StrEnum):
    """
    Why the source leaves open what a function does.
    """

    OUTSIDE_COMMIT = "outside the commit"
    """
    The code called is not in the commit, nor described among the standard library's.
    """

    UNDESCRIBED_USE = "undescribed use"
    """
    A function of the library is given an object with operators of its own, and what it
    does with that argument is not described.
    """

    UNKNOWN_CLASS = "unknown class"
    """
    The source does not decide the class of the value a method is called on.
    """

    UNKNOWN_NAME = "unknown name"
    """
    The source does not decide what the name called refers to.
    """

    DEPENDS_ON_VALUE = "depends on a value"
    """
    The step fails so for some values, and which it meets is decided while running.
    """

    CALLS_ARGUMENT = "calls an argument"
    """
    The function calls something it is given, so each caller decides what runs.
    """

    COMPUTED = "computed"
    """
    What is called, imported or accessed is computed while the program runs.
    """

    DECORATED = "decorated"
    """
    A decorator puts something in the place of the function or class called.
    """

    GENERATED_CODE = "generated code"
    """
    The code called is written by a metaclass, a base or a decorator while running.
    """

    UNKNOWN_BASE = "unknown base"
    """
    A class inherits from one the source does not decide.
    """

    PARTLY_UNKNOWN_CALLEE = "partly unknown callee"
    """
    The function called is in the commit, and what it does is itself partly unknown.
    """

    UNDECIDED_HANDLER = "undecided handler"
    """
    The source does not decide whether a handler around it catches the exception.
    """

    MAY_BE_DISCARDED = "may be discarded"
    """
    A context manager or a ``finally`` around it may discard the exception.
    """

    RUN_WHEN_DISCARDED = "run when discarded"
    """
    Python runs the method once nothing holds the object any more, which may be anywhere.
    """

    RUN_WHEN_ITERATED = "run when iterated"
    """
    A generator expression or a ``map`` runs the step for each item asked for, which may
    be anywhere, or never.
    """

    THROWN_IN = "thrown in"
    """
    A ``with`` block around which the function runs may end in any exception, which is
    raised again where the function yields.
    """

    SEVERAL_VALUES_STORED = "several values stored"
    """
    An object held several values, and which one is read is decided while running.
    """

    UNKNOWN_OBJECT = "unknown object"
    """
    The source does not decide which object is changed.
    """

    TOO_COMPLEX = "too complex"
    """
    The reading of the function gave up before its facts stood still.
    """

    UNREADABLE_SYNTAX = "unreadable syntax"
    """
    The code uses a construct this release does not follow.
    """


# %% certainty


class Certainty(ValidatedJSONModel):
    """
    How certain a fact is, with every assumption and reason it depends on.
    """

    level: CertaintyLevel
    """
    How certain the fact is.
    """

    assumptions: tuple[Assumption, ...] = ()
    """
    What must hold for the fact to hold, ordered by name.
    """

    reasons: tuple[OpenReason, ...] = ()
    """
    Why the source does not decide the fact, ordered by name; none unless it is unknown.
    """

    @classmethod
    def resting_on(
        cls,
        assumptions: Iterable[Assumption] = (),
        reasons: Iterable[OpenReason] = (),
    ) -> Certainty:
        """
        :param assumptions: What the fact assumes.
        :param reasons: What keeps the source from deciding it.
        :return: The certainty that leaves.
        """
        return cls.of_sets(frozenset(assumptions), frozenset(reasons))

    @classmethod
    @cache
    def of_sets(
        cls, assumptions: frozenset[Assumption], reasons: frozenset[OpenReason]
    ) -> Certainty:
        """
        As :meth:`resting_on`, always the same object for the same certainty.
        """
        assumed, undecided = tuple(sorted(assumptions)), tuple(sorted(reasons))
        if undecided:
            return cls(CertaintyLevel.UNKNOWN, assumed, undecided)
        return cls(
            CertaintyLevel.ASSUMED if assumed else CertaintyLevel.PROVED, assumed
        )

    def combined_with(self, *others: Certainty) -> Certainty:
        """
        :param others: The certainty of other facts.
        :return: The certainty of a fact that follows from this one and them.
        """
        return self.of_all((self, *others))

    @classmethod
    @cache
    def of_all(cls, every: tuple[Certainty, ...]) -> Certainty:
        """
        :param every: The certainty of some facts.
        :return: The certainty of a fact that follows from all of them.
        """
        return cls.resting_on(
            (one for certainty in every for one in certainty.assumptions),
            (one for certainty in every for one in certainty.reasons),
        )

    @cached_property
    def hashed(self) -> int:
        """
        The hash, worked out once.
        """
        return hash((self.level, self.assumptions, self.reasons))

    def __hash__(self) -> int:
        """
        :return: The hash of what it holds.
        """
        return self.hashed

    @cached_property
    def rank(self) -> tuple[int, int, int]:
        """
        Its place among certainties of one fact, the strongest first.
        """
        return (
            tuple(CertaintyLevel).index(self.level),
            len(self.reasons),
            len(self.assumptions),
        )
