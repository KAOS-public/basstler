"""
Chooses the pilot's questions by a seeded draw from every function the tests run.
"""

from __future__ import annotations

import ast
import random
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from functools import cached_property
from typing import Any

from repository_run import Record, RepositoryCopy, TestGroup
from run_recorder import OUTSIDE_ANY_TEST
from source_edit import EditedFunction, SourceEdit


class QuestionClass(StrEnum):
    """
    What a question asks of the code.
    """

    CALLERS = "factual: callers"
    """
    Which functions call this one.
    """

    REACH = "influence: reach"
    """
    Which test groups run this function.
    """

    COUNTERFACTUAL = "counterfactual"
    """
    Whether one test would still pass had one detail been different.
    """

    SEMI_FACTUAL = "semi-factual"
    """
    Whether one test keeps its result whatever the function's body does.
    """

    HYPOTHETICAL = "hypothetical change"
    """
    Which test groups break when a definition changes and its users do not.
    """

    GOAL = "goal to function"
    """
    Which function turns these arguments into these results.
    """


@dataclass(frozen=True)
class Question:
    """
    One question, with everything an answer may use.
    """

    identifier: str
    """
    The name its key and answers are filed under.
    """

    question_class: QuestionClass
    """
    What it asks.
    """

    text: str
    """
    The question as asked.
    """


@dataclass(frozen=True)
class DrawnQuestion:
    """
    A question with what its key is made from, which an answer never sees.
    """

    question: Question
    """
    The question as asked.
    """

    function: str
    """
    The qualified name of the definition it is about.
    """

    edit: SourceEdit | None = None
    """
    The change it supposes.
    """

    test: str | None = None
    """
    The test it asks about.
    """

    group: TestGroup | None = None
    """
    The group of that test.
    """


@dataclass
class QuestionDraw:
    """
    The draw of one repository's questions.
    """

    copy: RepositoryCopy
    """
    The copy the questions are about.
    """

    definitions: Sequence[Mapping[str, Any]]
    """
    The definitions the commit's catalogue lists.
    """

    record: Record
    """
    What the unchanged tests ran.
    """

    passing: Mapping[str, frozenset[str]]
    """
    The tests that pass unchanged in every run, by group.
    """

    seed: str
    """
    What decides every random choice.
    """

    questions_per_class: int = 2
    """
    How many questions of each class are drawn.
    """

    rejections: list[tuple[QuestionClass, str]] = field(default_factory=list)
    """
    The candidates drawn that no question could be made of.
    """

    @cached_property
    def functions(self) -> Mapping[str, Mapping[str, Any]]:
        """
        Every named source function that ran, by its qualified name.
        """
        ran = frozenset().union(*self.record.functions_by_test.values())
        return {
            definition["qualified_name"]: definition
            for definition in self.definitions
            if definition["kind"] in ("function", "method")
            and definition["qualified_name"] in ran
            and self.is_in_sources(definition)
            and definition["occurrence"] == 1
            and "<locals>" not in definition["qualified_name"]
            and not definition["name"].startswith("__")
        }

    def is_in_sources(self, definition: Mapping[str, Any]) -> bool:
        """
        Whether a definition is in a directory the copy imports its packages from.
        """
        path = self.copy.root / definition["file"]
        return any(path.is_relative_to(root) for root in self.copy.source_roots)

    @cached_property
    def tests_by_function(self) -> Mapping[str, Sequence[str]]:
        """
        The passing tests that ran each function, in order of their names.
        """
        passing = frozenset().union(*self.passing.values())
        tests: dict[str, list[str]] = {}
        for test in sorted(passing & self.record.functions_by_test.keys()):
            for function in self.record.functions_by_test[test]:
                tests.setdefault(function, []).append(test)
        return tests

    def group_of(self, test: str) -> TestGroup:
        """
        The group a test belongs to.
        """
        return next(
            group for group in self.copy.groups if test in self.passing[group.name]
        )

    def draw(self) -> Iterator[DrawnQuestion]:
        """
        Every question of the repository, class by class.
        """
        candidates = sorted(self.functions)
        yield from self.first(QuestionClass.CALLERS, candidates, self.callers)
        yield from self.first(QuestionClass.REACH, candidates, self.reach)
        yield from self.first(
            QuestionClass.COUNTERFACTUAL, candidates, self.counterfactual
        )
        yield from self.first(QuestionClass.SEMI_FACTUAL, candidates, self.semi_factual)
        yield from self.first(
            QuestionClass.HYPOTHETICAL, candidates, self.rename, count=1
        )
        yield from self.first(
            QuestionClass.HYPOTHETICAL, candidates, self.requirement, count=1, start=2
        )
        yield from self.first(
            QuestionClass.GOAL, sorted(self.record.examples), self.goal
        )

    def first(
        self,
        question_class: QuestionClass,
        candidates: Iterable[str],
        ask: Callable[[random.Random, Question, str], DrawnQuestion | None],
        count: int | None = None,
        start: int = 1,
    ) -> Iterator[DrawnQuestion]:
        """
        Ask about the first shuffled candidates a question can be made of.

        :param ask: Completes a question about a candidate, or gives ``None``.
        :param count: How many questions to ask, the class's usual number by default.
        :param start: The number of the first question.
        """
        generator = random.Random(f"{self.seed}/{self.copy.name}/{ask.__name__}")
        shuffled = list(candidates)
        generator.shuffle(shuffled)
        number = start
        for candidate in shuffled:
            if number == start + (count or self.questions_per_class):
                return
            blank = Question(
                identifier=f"{self.copy.name}-{question_class.name.lower()}-{number}",
                question_class=question_class,
                text="",
            )
            drawn = ask(generator, blank, candidate)
            if drawn is None:
                self.rejections.append((question_class, candidate))
                continue
            number += 1
            yield drawn

    @property
    def group_names(self) -> str:
        """
        The groups an answer chooses from, as written in a question.
        """
        return ", ".join(sorted(group.name for group in self.copy.groups))

    def worded(self, question: Question, text: str) -> Question:
        """
        A question with its text.
        """
        return Question(
            identifier=question.identifier,
            question_class=question.question_class,
            text=text,
        )

    def runs_outside_tests(self, function: str) -> bool:
        """
        Whether a function also ran while no test did, so a test's own run says less.
        """
        return function in self.record.functions_by_test.get(
            OUTSIDE_ANY_TEST, frozenset()
        )

    def callers(
        self, generator: random.Random, question: Question, function: str
    ) -> DrawnQuestion | None:
        """
        Ask who calls a function that some source function calls.
        """
        if not self.observed_callers(function):
            return None
        text = (
            f"Which functions of the source, tests aside, call `{function}` directly?"
        )
        return DrawnQuestion(question=self.worded(question, text), function=function)

    def observed_callers(self, function: str) -> frozenset[str]:
        """
        The source functions seen calling a function.
        """
        return frozenset(
            caller
            for called, caller in self.record.calls
            if called == function and caller in self.source_names and caller != function
        )

    @cached_property
    def source_names(self) -> frozenset[str]:
        """
        The qualified names of every function in the sources.
        """
        return frozenset(
            definition["qualified_name"]
            for definition in self.definitions
            if definition["kind"] in ("function", "method")
            and self.is_in_sources(definition)
        )

    def reach(
        self, generator: random.Random, question: Question, function: str
    ) -> DrawnQuestion | None:
        """
        Ask which groups' tests run a function.
        """
        if self.runs_outside_tests(function):
            return None
        text = (
            f"Which test groups have a test that runs `{function}`? "
            f"Choose from: {self.group_names}."
        )
        return DrawnQuestion(question=self.worded(question, text), function=function)

    def counterfactual(
        self, generator: random.Random, question: Question, function: str
    ) -> DrawnQuestion | None:
        """
        Ask whether a test that runs a function passes with one detail of it changed.
        """
        tests = self.tests_by_function.get(function, ())
        if self.runs_outside_tests(function) or not tests:
            return None
        edited = EditedFunction.from_definition(
            self.copy.root, self.functions[function]
        )
        changes = [
            edit for edit in edited.small_changes() if edit.compiles(edited.source)
        ]
        if not changes:
            return None
        edit = generator.choice(changes)
        test = generator.choice(tests)
        text = (
            f"Had `{function}` been written as below, would the test `{test}` still "
            f"pass?\n\n{edit.difference(self.copy.root)}"
        )
        return DrawnQuestion(
            question=self.worded(question, text),
            function=function,
            edit=edit,
            test=test,
            group=self.group_of(test),
        )

    def semi_factual(
        self, generator: random.Random, question: Question, function: str
    ) -> DrawnQuestion | None:
        """
        Ask whether a test keeps its result whatever a function's body does; a coin
        decides whether the test is drawn from those that run it or from the rest of the
        groups that do.
        """
        running = self.tests_by_function.get(function, ())
        edited = EditedFunction.from_definition(
            self.copy.root, self.functions[function]
        )
        edit = edited.raising()
        if (
            self.runs_outside_tests(function)
            or not running
            or not edit.compiles(edited.source)
        ):
            return None
        groups = sorted({self.group_of(test).name for test in running})
        others = sorted(
            frozenset().union(*(self.passing[group] for group in groups))
            - frozenset(running)
        )
        test = generator.choice(
            others if others and generator.random() < 0.5 else running
        )
        text = (
            f"Does the test `{test}` keep its result whatever the body of "
            f"`{function}` is replaced by?"
        )
        return DrawnQuestion(
            question=self.worded(question, text),
            function=function,
            edit=edit,
            test=test,
            group=self.group_of(test),
        )

    def rename(
        self, generator: random.Random, question: Question, function: str
    ) -> DrawnQuestion | None:
        """
        Ask which groups break when a definition alone is renamed.
        """
        edit = EditedFunction.from_definition(
            self.copy.root, self.functions[function]
        ).renamed()
        text = (
            f"Which test groups have a test that passes now and fails once the "
            f"definition of `{function}` is renamed and nothing else is changed? "
            f"Choose from: {self.group_names}."
        )
        return DrawnQuestion(
            question=self.worded(question, text), function=function, edit=edit
        )

    def requirement(
        self, generator: random.Random, question: Question, function: str
    ) -> DrawnQuestion | None:
        """
        Ask which groups break when a parameter's default is removed.
        """
        edited = EditedFunction.from_definition(
            self.copy.root, self.functions[function]
        )
        edits = [
            edit
            for edit in edited.required_parameters()
            if edit.compiles(edited.source)
        ]
        if not edits:
            return None
        edit = generator.choice(edits)
        text = (
            f"Which test groups have a test that passes now and fails once "
            f"`{function}` is changed as below and nothing else is? "
            f"Choose from: {self.group_names}.\n\n{edit.difference(self.copy.root)}"
        )
        return DrawnQuestion(
            question=self.worded(question, text), function=function, edit=edit
        )

    def goal(
        self, generator: random.Random, question: Question, function: str
    ) -> DrawnQuestion | None:
        """
        Ask for the function that gives two recorded results.
        """
        examples = sorted(
            (arguments, result)
            for arguments, result in self.record.examples[function].items()
            if self.says_something(arguments, result)
        )
        results = {result for _, result in examples}
        if function not in self.functions or len(results) < 2:
            return None
        first, second = generator.sample(sorted(results), 2)
        shown = [
            next(example for example in examples if example[1] == result)
            for result in (first, second)
        ]
        lines = "\n".join(
            f"- {self.values_alone(arguments)} gives {result}"
            for arguments, result in shown
        )
        text = f"Which function of the source gives these results?\n\n{lines}"
        return DrawnQuestion(question=self.worded(question, text), function=function)

    def says_something(self, arguments: str, result: str) -> bool:
        """
        Whether a result is more than a yes or no, nothing, or an argument given back.
        """
        if result in ("None", "True", "False", "''", "[]", "()", "{}"):
            return False
        return result not in self.values_alone(arguments)

    def values_alone(self, arguments: str) -> str:
        """
        Recorded arguments without the parameters' names, which would name the function.
        """
        tree = ast.parse(arguments, mode="eval").body
        if not isinstance(tree, ast.Dict):
            return arguments
        return "(" + ", ".join(ast.unparse(value) for value in tree.values) + ")"
