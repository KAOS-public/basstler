"""
Questions about what the functions of a commit do, answered with EQL.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from krrood.entity_query_language.factories import an, entity, variable

from basstler.code_catalogue.definitions import StaticTruth
from basstler.code_catalogue.effects.certainty import Assumption
from basstler.code_catalogue.effects.facts import (
    CallRecord,
    EvidenceRecord,
    FactsOfCommit,
    FunctionFacts,
)
from basstler.code_catalogue.effects.observations import Aspect
from basstler.code_questions.answer import WrittenAnswer
from basstler.code_questions.condition_text import ConditionText
from basstler.code_questions.conditions import Judgement
from basstler.code_questions.exceptions import FunctionNotInCommit
from basstler.code_questions.function_summary import FunctionSummary
from basstler.code_questions.questions import CodeQuestion

# %% which functions


@dataclass(frozen=True)
class JudgedFunction:
    """
    A function in an answer, with what puts it there.
    """

    function: FunctionFacts
    """
    The function.
    """

    judgements: tuple[Judgement, ...]
    """
    The judgement of each condition that decides it.
    """

    @property
    def is_likely(self) -> bool:
        """
        Whether, where it is undecided, a step names just what is asked about.
        """
        return any(
            ground.is_likely for one in self.judgements for ground in one.grounds[:1]
        )

    @property
    def name_line(self) -> str:
        """
        Its name and place.
        """
        key = self.function.key
        return f"  {key.place.qualified_name}  {key.place.file}:{key.line}"

    @property
    def lines(self) -> Iterator[str]:
        """
        Its name and place, then the best ground of each condition.
        """
        yield self.name_line
        texts = [
            f"{one.grounds[0].text}"
            + (f"  and {len(one.grounds) - 1} more" if len(one.grounds) > 1 else "")
            for one in self.judgements
            if one.grounds
        ]
        for text in dict.fromkeys(texts):
            yield f"      {text}"


@dataclass(frozen=True)
class FunctionAnswer(WrittenAnswer):
    """
    The functions a condition holds for, and those the source leaves undecided.
    """

    found: tuple[JudgedFunction, ...]
    """
    The functions it holds for.
    """

    undecided: tuple[JudgedFunction, ...]
    """
    The functions it may hold for, those with the most telling reason first.
    """

    excluded: int
    """
    How many functions it does not hold for.
    """

    resting_on: tuple[Assumption, ...]
    """
    What must hold for no function to do more than the answer takes it to do.
    """

    limits: tuple[str, ...] = ()
    """
    What the question does not look at that a reader may expect.
    """

    undecided_shown: int = 20
    """
    How many undecided functions to write out.
    """

    is_detailed: bool = True
    """
    Whether to write out what puts each function in the answer.
    """

    @property
    def lines(self) -> Iterator[str]:
        yield f"{len(self.found)} found"
        for one in self.found:
            yield from self.lines_about(one)
        yield f"{len(self.undecided)} undecided: the source does not say"
        for one in self.undecided[: self.undecided_shown]:
            yield from self.lines_about(one)
        hidden = len(self.undecided) - self.undecided_shown
        if hidden > 0:
            yield f"  {hidden} more, shown with --undecided {len(self.undecided)}"
        yield f"{self.excluded} excluded"
        yield (
            f"what the answer says does not happen rests on: "
            f"{', '.join(self.resting_on)}"
        )
        for limit in self.limits:
            yield f"note: {limit}"
        if not self.is_detailed:
            yield "--detail adds the step that puts each function in the answer"
        yield from self.unreadable_lines

    def lines_about(self, judged: JudgedFunction) -> Iterator[str]:
        """
        :param judged: A function in the answer.
        :return: What the answer writes of it.
        """
        return judged.lines if self.is_detailed else iter((judged.name_line,))


@dataclass(frozen=True)
class FunctionQuestion(CodeQuestion):
    """
    For which functions, lambdas and module top levels a condition holds.
    """

    commit: FactsOfCommit
    """
    What the functions of the commit do.
    """

    text: str
    """
    The condition, as :class:`ConditionText` reads it.
    """

    undecided_shown: int = 20
    """
    As :attr:`FunctionAnswer.undecided_shown`.
    """

    is_detailed: bool = True
    """
    As :attr:`FunctionAnswer.is_detailed`.
    """

    def answer(self) -> FunctionAnswer:
        condition = ConditionText(self.commit, self.text).condition
        functions = list(self.commit.functions.values())
        asked = variable(FunctionFacts, domain=functions)
        found = list(an(entity(asked).where(condition.surely(asked))).evaluate())
        asked = variable(FunctionFacts, domain=functions)
        undecided = list(an(entity(asked).where(condition.undecided(asked))).evaluate())

        def judged(function: FunctionFacts, truth: StaticTruth) -> JudgedFunction:
            """
            :param function: A function.
            :param truth: The judgements that put it in this part of the answer.
            :return: It with them.
            """
            judgements = (part.judgement(function) for part in condition.parts)
            return JudgedFunction(
                function, tuple(one for one in judgements if one.truth is truth)
            )

        return FunctionAnswer(
            tuple(judged(one, StaticTruth.YES) for one in found),
            tuple(
                sorted(
                    (judged(one, StaticTruth.UNKNOWN) for one in undecided),
                    key=lambda one: not one.is_likely,
                )
            ),
            len(functions) - len(found) - len(undecided),
            tuple(
                sorted(
                    {Assumption.NO_FAULTS}.union(
                        *(
                            one.known.assumptions
                            for one in functions
                            if any(
                                part.judgement(one).truth is StaticTruth.NO
                                for part in condition.parts
                            )
                        )
                    )
                )
            ),
            tuple(
                dict.fromkeys(
                    part.limit for part in condition.parts if part.limit is not None
                )
            ),
            self.undecided_shown,
            self.is_detailed,
            unreadable_files=self.commit.unreadable_files,
        )


# %% one function


@dataclass(frozen=True)
class FunctionDescription(WrittenAnswer):
    """
    Everything known of what one function does.
    """

    function: FunctionFacts
    """
    The function.
    """

    @property
    def lines(self) -> Iterator[str]:
        record = self.function.record()
        place = record.function
        yield f"{place.qualified_name}  {place.file}:{record.line}"
        yield from self.section(
            "calls itself", (self.call_line(call) for call in record.calls)
        )
        for aspect in (Aspect.READS, Aspect.CHANGES, Aspect.RAISES):
            yield from self.section(
                f"{aspect}, itself or through what it calls",
                (
                    self.line(fact.subject, fact.evidence)
                    for fact in record.facts
                    if fact.aspect is aspect
                ),
            )
        yield from self.section(
            "left open by the source",
            (
                self.line(
                    f"{step.called_name or step.argument or 'a step'}: what it "
                    f"{', '.join(step.aspects)}",
                    step.evidence,
                )
                for step in record.open_steps
            ),
        )
        result = [*record.result_decided_by]
        if record.result_is_open:
            result.append("something unknown")
        yield from self.section("result may come from", iter(result))
        if record.open_steps:
            yield "not complete: a step left open may do more than is listed"
        yield f"otherwise complete, as long as: {', '.join(record.complete_if)}"

    @staticmethod
    def section(title: str, lines: Iterator[str]) -> Iterator[str]:
        """
        :param title: What the lines list.
        :param lines: The lines.
        :return: Them under the title, which says when there are none.
        """
        written = list(lines)
        yield f"  {title}:" + ("" if written else " nothing seen")
        for line in written:
            yield f"    {line}"

    @classmethod
    def call_line(cls, call: CallRecord) -> str:
        """
        :param call: A call.
        :return: It on one line.
        """
        later = "  (only prepares it)" if call.only_prepares else ""
        return cls.line(f"{call.called.qualified_name}{later}", call.evidence)

    @staticmethod
    def line(subject: str, evidence: EvidenceRecord) -> str:
        """
        :param subject: What a function does.
        :param evidence: Where, and how certain.
        :return: Both on one line.
        """
        return evidence.line_about(subject)


@dataclass(frozen=True)
class DescriptionQuestion(CodeQuestion):
    """
    What one function calls, reads, changes, raises and gives.
    """

    commit: FactsOfCommit
    """
    What the functions of the commit do.
    """

    qualified_name: str
    """
    The function's qualified name.
    """

    is_detailed: bool = True
    """
    Whether to say of each thing where it happens and what it rests on.
    """

    def answer(self) -> WrittenAnswer:
        """
        :meth:`CodeQuestion.answer`, refusing a name no function has.

        :raises FunctionNotInCommit: If the commit defines no such function.
        """
        found = self.commit.named(self.qualified_name)
        if not found:
            raise FunctionNotInCommit.from_names(
                self.qualified_name,
                (key.place.qualified_name for key in self.commit.functions),
            )
        return DescriptionsOfFunctions(
            tuple(
                map(FunctionDescription if self.is_detailed else FunctionSummary, found)
            ),
            unreadable_files=self.commit.unreadable_files,
        )


@dataclass(frozen=True)
class DescriptionsOfFunctions(WrittenAnswer):
    """
    The descriptions of all functions of one name.
    """

    descriptions: tuple[FunctionDescription | FunctionSummary, ...]
    """
    One for each.
    """

    @property
    def lines(self) -> Iterator[str]:
        for one in self.descriptions:
            yield from one.lines
        yield from self.unreadable_lines
