"""
The page and the JSON document a comparison is written as.
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import asdict, dataclass
from enum import StrEnum
from typing import Any

from basstler.behaviour_diff.behaviour import BehaviourReport, FunctionFinding
from basstler.behaviour_diff.call_comparison import (
    CallSource,
    CallVerdict,
    ComparedCall,
    SourceFinding,
)
from basstler.behaviour_diff.value_text import (
    DifferenceText,
    DifferenceTexts,
    ValueText,
)
from basstler.class_property import classproperty
from basstler.render_common import TemplatePage

# %% what the page says about a function


class FunctionVerdict(StrEnum):
    """
    What is known about one function, the most telling first.
    """

    DIFFERENT = "does something else"
    SAME = "same on every call"
    """
    At least three recorded calls did the same.
    """

    FEW_CALLS = "same, but on one or two calls"
    NOT_COMPARED = "no call to compare"


ENOUGH_CALLS = 3
"""
How many recorded calls that did the same are worth calling a function the same, as the
experiment's protocol fixes it.
"""


@dataclass(frozen=True, kw_only=True)
class ArgumentText:
    """
    One argument of a call as a reader sees it.
    """

    name: str
    """
    Its name.
    """

    text: str
    """
    Its value.
    """


@dataclass(frozen=True, kw_only=True)
class ExampleCall:
    """
    One call that does something else after the change.
    """

    source: str
    """
    Where the call comes from, as a letter of :class:`CallSource`.
    """

    test: str
    """
    The test it was made in, empty for a call made outside tests.
    """

    arguments: tuple[ArgumentText, ...]
    """
    What it was given.
    """

    differences: tuple[DifferenceText, ...]
    """
    What it did differently.
    """

    alike: int
    """
    How many calls differ in just this way, itself included.
    """


@dataclass(frozen=True, kw_only=True)
class SourceSummary:
    """
    What the calls of one source came to.
    """

    source: str
    """
    The source, as a letter of :class:`CallSource`.
    """

    counts: dict[str, int]
    """
    How many calls have each :class:`CallVerdict`.
    """

    same_inputs: int
    """
    How many different inputs the calls that did the same were given.
    """

    running_the_change: int
    """
    How many of the calls ran a changed line.
    """

    hidden_as_noise: int
    """
    In how many calls something differs that also differs without any change.
    """

    obstacles: dict[str, int]
    """
    How many calls could not be compared, by the reason.
    """

    @classmethod
    def of(cls, finding: SourceFinding) -> SourceSummary:
        """
        :param finding: What a source shows of one function.
        :return: Its counts.
        """
        return cls(
            source=finding.source.value,
            counts={
                verdict.value: len(finding.with_verdict(verdict))
                for verdict in CallVerdict
            },
            same_inputs=len(
                {
                    json.dumps(call.arguments)
                    for call in finding.with_verdict(CallVerdict.SAME)
                }
            ),
            running_the_change=sum(call.runs_the_change for call in finding.calls),
            hidden_as_noise=sum(
                bool(call.hidden_differences) for call in finding.calls
            ),
            obstacles=dict(finding.obstacles),
        )


@dataclass(frozen=True, kw_only=True)
class FunctionSection:
    """
    What the page shows of one function.
    """

    name: str
    """
    Its file and qualified name.
    """

    verdict: FunctionVerdict
    """
    What is known about it.
    """

    same_calls: int
    """
    How many recorded calls did the same.
    """

    same_calls_running_the_change: int
    """
    How many of these ran a changed line.
    """

    examples: tuple[ExampleCall, ...]
    """
    Calls that do something else, each in a way of its own.
    """

    ways: int
    """
    In how many ways calls differ, those shown included.
    """

    sources: tuple[SourceSummary, ...]
    """
    What the calls of each source came to.
    """

    text_difference: tuple[str, ...]
    """
    The lines of the diff of its code.
    """

    @property
    def file(self) -> str:
        """
        The function's file.
        """
        return self.name.partition("::")[0]

    @property
    def qualified_name(self) -> str:
        """
        The function's name within its file.
        """
        return self.name.partition("::")[2]

    @property
    def reason(self) -> str:
        """
        Why no call could be compared.
        """
        other_input = sum(
            source.counts[CallVerdict.OTHER_INPUT] for source in self.sources
        )
        if other_input:
            return (
                f"{other_input} calls were given something else after the change, as what "
                "calls the function changed too."
            )
        obstacles = [
            reason
            for source in self.sources
            if source.source == CallSource.REPLAY
            for reason in source.obstacles
        ]
        if obstacles:
            return (
                "Tests call it on one side only, and it cannot be called by itself: "
                f"{obstacles[0]}."
            )
        return "None of the tests that were run calls it on both sides."


@dataclass(frozen=True, kw_only=True)
class SectionBuilder:
    """
    Turns what is known about a function into what the page shows.
    """

    finding: FunctionFinding
    """
    What is known.
    """

    most_examples: int = 6
    """
    How many calls are shown.
    """

    def section(self) -> FunctionSection:
        """
        :return: What the page shows.
        """
        same = self.finding.recorded_same_calls
        examples = self.examples()
        return FunctionSection(
            name=self.finding.function.name,
            verdict=self.verdict(len(same)),
            same_calls=len(same),
            same_calls_running_the_change=sum(call.runs_the_change for call in same),
            examples=examples[: self.most_examples],
            ways=len(examples),
            sources=tuple(map(SourceSummary.of, self.finding.sources)),
            text_difference=self.finding.function.text_difference(),
        )

    def verdict(self, same_calls: int) -> FunctionVerdict:
        """
        :param same_calls: How many recorded calls did the same.
        :return: What is known about the function.
        """
        if self.finding.shows_difference:
            return FunctionVerdict.DIFFERENT
        if same_calls >= ENOUGH_CALLS:
            return FunctionVerdict.SAME
        return FunctionVerdict.FEW_CALLS if same_calls else FunctionVerdict.NOT_COMPARED

    def examples(self) -> tuple[ExampleCall, ...]:
        """
        :return: One call for each way calls differ: those made in tests first, then the
            replayed, then the made-up ones, the most common way first.
        """
        shown: set[tuple[DifferenceText, ...]] = set()
        examples: list[ExampleCall] = []
        for source in self.finding.sources:
            ways: dict[tuple[DifferenceText, ...], list[ComparedCall]] = defaultdict(
                list
            )
            for call in source.with_verdict(CallVerdict.DIFFERENT):
                ways[DifferenceTexts(differences=call.differences).texts()].append(call)
            for way, calls in sorted(ways.items(), key=lambda each: -len(each[1])):
                if way not in shown:
                    shown.add(way)
                    examples.append(self.example(source.source, way, calls))
        return tuple(examples)

    @staticmethod
    def example(
        source: CallSource, way: tuple[DifferenceText, ...], calls: list[ComparedCall]
    ) -> ExampleCall:
        """
        :param source: Where the calls come from.
        :param way: In what they differ.
        :param calls: The calls that differ in this way.
        :return: The one with the shortest input.
        """
        call = min(calls, key=lambda each: len(json.dumps(each.arguments)))
        return ExampleCall(
            source=source.value,
            test=call.test if source is CallSource.BOTH_RUNS else "",
            arguments=tuple(
                ArgumentText(name=name, text=ValueText(longest=260).of(value))
                for name, value in call.arguments.items()
            ),
            differences=way,
            alike=len(calls),
        )


# %% the page


@dataclass(frozen=True, kw_only=True)
class BehaviourPage(TemplatePage):
    """
    One self-contained page showing what a change makes functions do differently.
    """

    title: str
    """
    What was compared.
    """

    report: BehaviourReport
    """
    What is known.
    """

    @classproperty
    def template(cls) -> str:
        return "behaviour_diff.html"

    @property
    def sections(self) -> tuple[FunctionSection, ...]:
        """
        The functions, those that do something else first.
        """
        order = list(FunctionVerdict)
        sections = (
            SectionBuilder(finding=finding).section()
            for finding in self.report.findings
        )
        return tuple(
            sorted(sections, key=lambda each: (order.index(each.verdict), each.name))
        )

    def document(self) -> dict[str, Any]:
        """
        :return: The page's content as JSON data.
        """
        return {
            "title": self.title,
            "base": self.report.base,
            "head": self.report.head,
            "seconds": self.report.seconds,
            "tests": list(self.report.tests),
            "lines_run": self.report.lines_run,
            "unchanged": [each.name for each in self.report.unchanged],
            "functions": [asdict(section) for section in self.sections],
        }

    def render(self) -> str:
        """
        :return: The page as HTML.
        """
        sections = self.sections
        return self.render_template(
            title=self.title,
            report=self.report,
            groups=[
                (verdict, [each for each in sections if each.verdict is verdict])
                for verdict in FunctionVerdict
            ],
            verdicts=FunctionVerdict,
            sources=CallSource,
        )
