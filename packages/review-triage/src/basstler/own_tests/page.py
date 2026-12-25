"""
What a reader sees of a comparison: short texts, the telling ones first.
"""

from __future__ import annotations

import ast
import difflib
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

import jinja2

from basstler.own_tests.comparison import ComparisonResult
from basstler.own_tests.returned_values import FunctionValues, ValuesOutcome
from basstler.own_tests.verdict import Label, TestVerdict
from basstler.text_file import TextFile

PAGE_TEMPLATE = Path(__file__).with_name("page.html.jinja")
"""
The page.
"""

# %% two texts and where they differ


@dataclass(frozen=True, kw_only=True)
class ShownDifference:
    """
    Two texts, shortened to the places where they differ.
    """

    before: str
    """
    The text before the change.
    """

    after: str
    """
    The text after it.
    """

    @classmethod
    def between(cls, *, before: str, after: str, longest: int = 400) -> ShownDifference:
        """
        :param longest: The most characters either side keeps.
        :return: Both texts, each cut down to what surrounds the first difference when
            it is longer than that.
        """
        before, after = cls.unquoted(text=before), cls.unquoted(text=after)
        if max(len(before), len(after)) <= longest:
            return cls(before=before, after=after)
        old, new = before.splitlines(), after.splitlines()
        if len(old) > 3 and len(new) > 3:
            changed = [
                line
                for line in difflib.unified_diff(old, new, lineterm="", n=1)
                if not line.startswith(("---", "+++", "@@"))
            ]
            before = "\n".join(line[1:] for line in changed if line[0] in " -")
            after = "\n".join(line[1:] for line in changed if line[0] in " +")
        same = next(
            (
                place
                for place, (one, other) in enumerate(zip(before, after, strict=False))
                if one != other
            ),
            min(len(before), len(after)),
        )
        start = max(0, same - 60)
        return cls(
            before=cls.cut(text=before, start=start, longest=longest),
            after=cls.cut(text=after, start=start, longest=longest),
        )

    @staticmethod
    def unquoted(*, text: str) -> str:
        """
        :return: The text a Python string of several lines stands for, else *text*.
        """
        if "\\n" not in text or text[0] not in "'\"" or text[-1] != text[0]:
            return text
        return ast.literal_eval(text)

    @staticmethod
    def cut(*, text: str, start: int, longest: int) -> str:
        """
        :return: *longest* characters of *text* from *start*, marked where it goes on.
        """
        end = start + longest
        return (
            f"{'… ' if start else ''}{text[start:end]}{' …' if end < len(text) else ''}"
        )


# %% one test


@dataclass(frozen=True, kw_only=True)
class ShownTest:
    """
    One test as the page and the document show it.
    """

    label: Label
    """
    What it shows.
    """

    test: str
    """
    Pytest's name of the test.
    """

    words: str
    """
    What it is about, from its documentation or its name.
    """

    case: str
    """
    The parameters of the case shown, empty when there are none.
    """

    cases: int
    """
    How many cases the test has.
    """

    cases_alike: int
    """
    How many of them have the label.
    """

    reason: str
    """
    What is missing before the change, or why nothing is known.
    """

    check: str
    """
    The check or the function that differs.
    """

    subject: str
    """
    The part of the check whose value is shown, empty when it is all of it.
    """

    before: str
    """
    What it gave before the change.
    """

    after: str
    """
    What it gives after the change.
    """

    @classmethod
    def of(cls, *, shown: TestVerdict) -> ShownTest:
        """
        :return: The test as shown.
        """
        verdict = shown.verdict
        words = " ".join(shown.test.summary.split()).replace("``", "")
        name = shown.test.qualified_name.rpartition(".")[2]
        spoken = name.removeprefix("test_").replace("_", " ").strip()
        difference = ShownDifference.between(before=verdict.before, after=verdict.after)
        return cls(
            label=verdict.label,
            test=shown.test.test_identifier,
            words=words or spoken[:1].upper() + spoken[1:],
            case=shown.shown_case.partition("[")[2].removesuffix("]"),
            cases=len(shown.verdicts),
            cases_alike=shown.cases_alike,
            reason=verdict.reason,
            check=verdict.check,
            subject=verdict.subject,
            before=difference.before,
            after=difference.after,
        )


@dataclass(frozen=True, kw_only=True)
class TestGroup:
    """
    The tests that share a missing thing or a reason.
    """

    __test__ = False

    reason: str
    """
    What they share.
    """

    tests: tuple[ShownTest, ...]
    """
    The tests.
    """

    @classmethod
    def grouped(cls, *, tests: Iterable[ShownTest]) -> tuple[TestGroup, ...]:
        """
        :return: The tests by their reason, the largest group first.
        """
        found: dict[str, list[ShownTest]] = {}
        for test in tests:
            found.setdefault(test.reason, []).append(test)
        groups = [cls(reason=reason, tests=tuple(one)) for reason, one in found.items()]
        return tuple(sorted(groups, key=lambda group: -len(group.tests)))


# %% one function's values


@dataclass(frozen=True, kw_only=True)
class ShownValue:
    """
    A changed function whose same call gives back something else.
    """

    path: str
    """
    The function's file.
    """

    function: str
    """
    Its qualified name.
    """

    arguments: str
    """
    What the call shown is made with.
    """

    before: str
    """
    What it gave back before the change.
    """

    after: str
    """
    What it gives back after the change.
    """

    calls_alike: int
    """
    How many calls give back something else.
    """

    calls: int
    """
    How many calls were compared.
    """

    @classmethod
    def of(cls, *, values: FunctionValues) -> ShownValue:
        """
        :return: The shortest of the function's differences as shown.
        """
        shown = min(
            values.differences, key=lambda one: len(one.before) + len(one.after)
        )
        difference = ShownDifference.between(before=shown.before, after=shown.after)
        return cls(
            path=values.path,
            function=values.function,
            arguments=ShownDifference.cut(
                text=shown.call.arguments, start=0, longest=160
            ),
            before=difference.before,
            after=difference.after,
            calls_alike=len(values.differences),
            calls=values.calls_compared,
        )


# %% the whole page


@dataclass(frozen=True, kw_only=True)
class OwnTestsPage:
    """
    The page and the JSON document of a comparison.
    """

    result: ComparisonResult
    """
    What the change's own tests show.
    """

    @cached_property
    def tests(self) -> tuple[ShownTest, ...]:
        """
        The tests, the most telling label first.
        """
        order = list(Label)
        return tuple(
            sorted(
                (ShownTest.of(shown=one) for one in self.result.tests),
                key=lambda one: order.index(one.label),
            )
        )

    def labelled(self, *labels: Label) -> tuple[ShownTest, ...]:
        """
        :return: The tests with one of *labels*.
        """
        return tuple(test for test in self.tests if test.label in labels)

    @cached_property
    def values(self) -> tuple[ShownValue, ...]:
        """
        The changed functions that give back something else.
        """
        return tuple(
            ShownValue.of(values=one) for one in self.result.values if one.differences
        )

    @cached_property
    def values_not_known(self) -> dict[str, str]:
        """
        Why nothing is known of what a function gives back, by its name.
        """
        return {
            one.function: one.reason_unknown
            for one in self.result.values
            if one.outcome is ValuesOutcome.NOT_KNOWN
        }

    @cached_property
    def functions_not_called(self) -> dict[str, list[str]]:
        """
        The changed functions no test ran, by file.
        """
        found: dict[str, list[str]] = {}
        for function in self.result.functions_not_called:
            found.setdefault(function.path.as_posix(), []).append(
                function.qualified_name
            )
        return found

    def html(self) -> str:
        """
        :return: The page, which needs no other file.
        """
        environment = jinja2.Environment(
            autoescape=True, trim_blocks=True, lstrip_blocks=True
        )
        return environment.from_string(TextFile(path=PAGE_TEMPLATE).read()).render(
            page=self, result=self.result, Label=Label, TestGroup=TestGroup
        )

    def document(self) -> dict[str, object]:
        """
        :return: The page's content as JSON data.
        """
        result = self.result
        return {
            "title": result.title,
            "base": result.base,
            "head": result.head,
            "install_seconds": result.install_seconds,
            "run_seconds": result.run_seconds,
            "tests": [vars(test) for test in self.tests],
            "values": [vars(value) for value in self.values],
            "values_not_known": self.values_not_known,
            "changed_functions": len(result.functions),
            "functions_not_called": self.functions_not_called,
        }
