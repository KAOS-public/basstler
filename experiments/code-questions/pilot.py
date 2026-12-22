"""
The pilot's steps: draw the questions, make every change and run it for the keys, and
score the answers.
"""

from __future__ import annotations

import argparse
import json
import subprocess
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

from copies import basstler_copy, krrood_copy
from questions import DrawnQuestion, QuestionClass, QuestionDraw
from repository_run import (
    FunctionNames,
    Record,
    RepositoryCopy,
    TestGroup,
    install_recorder,
)

SEED = "code questions, pilot 1"
"""
What decides every random choice; never changed after the questions were drawn.
"""

TESTS_RUN_AGAIN = 40
"""
How many failing tests of a group are run once more, to tell a break from a flaky test.
"""


class Answer(StrEnum):
    """
    A yes or no, spelled as answers and keys spell it.
    """

    YES = "yes"
    """
    What the question asks is so.
    """

    NO = "no"
    """
    It is not.
    """


@dataclass(frozen=True)
class PilotFolder:
    """
    The files of one repository's pilot, outside the repositories asked about.
    """

    root: Path
    """
    The folder holding them.
    """

    def passing_runs(self) -> tuple[Path, Path]:
        """
        The tests that passed in two unchanged runs.
        """
        return self.root / "passing-1.json", self.root / "passing-2.json"

    @property
    def catalogue(self) -> Path:
        """
        The catalogue of the commit.
        """
        return self.root / "catalogue.json"

    @property
    def record(self) -> Path:
        """
        What the processes of the recorded run wrote.
        """
        return self.root / "record"


@dataclass(frozen=True)
class Pilot:
    """
    The pilot on one repository.
    """

    copy: RepositoryCopy
    """
    The throwaway copy that is changed and run.
    """

    folder: PilotFolder
    """
    Where its runs are kept.
    """

    def run_unchanged(self) -> None:
        """
        Run every group twice, once recorded and once not.
        """
        install_recorder(self.copy.python)
        first, second = self.folder.passing_runs()
        for file, output in ((first, self.folder.record), (second, None)):
            passed = self.copy.run_groups(output=output)
            self.copy.restore()
            file.write_text(
                json.dumps({group: sorted(tests) for group, tests in passed.items()}),
                encoding="utf-8",
            )

    def draw(self) -> QuestionDraw:
        """
        The draw of the repository's questions, the same one every time.
        """
        catalogue = json.loads(self.folder.catalogue.read_text(encoding="utf-8"))
        definitions = catalogue["definitions"]
        first, second = (
            json.loads(file.read_text(encoding="utf-8"))
            for file in self.folder.passing_runs()
        )
        return QuestionDraw(
            copy=self.copy,
            definitions=definitions,
            record=Record.read(
                self.folder.record,
                FunctionNames.from_definitions(self.copy.root, definitions),
            ),
            passing={
                group: frozenset(first[group]) & frozenset(second[group])
                for group in first
            },
            seed=SEED,
        )

    def keys(self) -> Iterator[dict[str, Any]]:
        """
        The key of every question, each found by running.
        """
        draw = self.draw()
        for drawn in draw.draw():
            yield {
                "identifier": drawn.question.identifier,
                "function": drawn.function,
                **self.key(draw, drawn),
            }

    def key(self, draw: QuestionDraw, drawn: DrawnQuestion) -> dict[str, Any]:
        """
        What running says about one question.
        """
        match drawn.question.question_class:
            case QuestionClass.CALLERS:
                observed = draw.observed_callers(drawn.function)
                return {
                    "answer": sorted(observed),
                    "refuted": sorted(self.refuted_callers(draw, drawn.function)),
                }
            case QuestionClass.REACH:
                tests = draw.tests_by_function[drawn.function]
                return {"answer": sorted({draw.group_of(test).name for test in tests})}
            case QuestionClass.COUNTERFACTUAL:
                return self.key_of_one_test(drawn)
            case QuestionClass.SEMI_FACTUAL:
                return self.key_of_any_body(draw, drawn)
            case QuestionClass.HYPOTHETICAL:
                return self.key_of_groups(draw, drawn)
            case QuestionClass.GOAL:
                return {"answer": drawn.function}

    def refuted_callers(self, draw: QuestionDraw, function: str) -> frozenset[str]:
        """
        The source functions seen calling another function of the same name, and never
        this one.
        """
        name = function.rpartition(".")[2]
        return frozenset(
            caller
            for called, caller in draw.record.calls
            if called.rpartition(".")[2] == name
            and called != function
            and caller in draw.source_names
        ) - draw.observed_callers(function)

    def passes(self, drawn: DrawnQuestion, output: Path | None = None) -> bool:
        """
        Whether the question's test passes on its own.

        :param output: Where to record what it runs, ``None`` to record nothing.
        """
        if drawn.group is None or drawn.test is None:
            raise ValueError(f"{drawn.question.identifier} asks about no test")
        return drawn.test in self.copy.run_tests(
            drawn.group, tests=(drawn.test,), output=output
        )

    def passes_changed(self, drawn: DrawnQuestion) -> bool:
        """
        Whether the question's test passes on its own once the change is made.
        """
        if drawn.edit is None:
            raise ValueError(f"{drawn.question.identifier} supposes no change")
        drawn.edit.apply(self.copy.root)
        passed = self.passes(drawn)
        self.copy.restore()
        return passed

    def key_of_one_test(self, drawn: DrawnQuestion) -> dict[str, Any]:
        """
        Whether a test passes with a change, and without it.
        """
        alone = self.passes(drawn)
        changed = self.passes_changed(drawn)
        return {
            "answer": Answer.YES if changed else Answer.NO,
            "is_settled": alone,
        }

    def key_of_any_body(
        self, draw: QuestionDraw, drawn: DrawnQuestion
    ) -> dict[str, Any]:
        """
        Whether a test never runs a function, or fails once the function raises.
        """
        output = self.folder.root / "alone" / drawn.question.identifier
        alone = self.passes(drawn, output=output)
        record = Record.read(
            output, FunctionNames.from_definitions(self.copy.root, draw.definitions)
        )
        runs = any(
            drawn.function in functions
            for functions in record.functions_by_test.values()
        )
        changed = self.passes_changed(drawn)
        return {
            "answer": Answer.NO if runs else Answer.YES,
            "test_runs_the_function": runs,
            "passes_when_it_raises": changed,
            "is_settled": alone and changed != runs,
        }

    def key_of_groups(self, draw: QuestionDraw, drawn: DrawnQuestion) -> dict[str, Any]:
        """
        The groups with a test that passes unchanged and fails twice with the change.
        """
        if drawn.edit is None:
            raise ValueError(f"{drawn.question.identifier} supposes no change")
        drawn.edit.apply(self.copy.root)
        passed = self.copy.run_groups()
        broken = {
            group: draw.passing[group.name] - passed[group.name]
            for group in self.copy.groups
        }
        confirmed = sorted(
            group.name
            for group, tests in broken.items()
            if self.fail_again(group, sorted(tests)[:TESTS_RUN_AGAIN])
        )
        self.copy.restore()
        running = frozenset(draw.tests_by_function.get(drawn.function, ()))
        return {
            "answer": confirmed,
            "failing_tests": {
                group.name: len(tests)
                for group, tests in broken.items()
                if group.name in confirmed
            },
            "failing_tests_that_do_not_run_it": sum(
                len(tests - running)
                for group, tests in broken.items()
                if group.name in confirmed
            ),
        }

    def fail_again(self, group: TestGroup, tests: Sequence[str]) -> bool:
        """
        Whether any of some tests fails once more, so a flaky one breaks no group.
        """
        return bool(tests) and bool(
            frozenset(tests) - self.copy.run_tests(group, tests=tests)
        )


def reproduces(copy: RepositoryCopy, function: str, text: str) -> bool:
    """
    Whether a function gives the results a goal question lists, by calling it.

    :param function: Its qualified name.
    :param text: The question's text.
    """
    examples = [
        line.removeprefix("- ") for line in text.splitlines() if line.startswith("- ")
    ]
    program = Path(__file__).with_name("call_function.py")
    return (
        subprocess.run(
            [copy.python, program, function, *examples],
            cwd=copy.root,
            env=copy.environment(None),
            capture_output=True,
            check=False,
        ).returncode
        == 0
    )


def is_right(
    question: Mapping[str, Any],
    key: Mapping[str, Any],
    answer: str | Sequence[str],
    copy: RepositoryCopy,
) -> bool:
    """
    Whether an answer agrees with everything the runs showed.
    """
    match QuestionClass(question["question_class"]):
        case QuestionClass.CALLERS:
            return set(key["answer"]) <= set(answer) and not (
                set(key["refuted"]) & set(answer)
            )
        case QuestionClass.REACH | QuestionClass.HYPOTHETICAL:
            return set(key["answer"]) == set(answer)
        case QuestionClass.COUNTERFACTUAL | QuestionClass.SEMI_FACTUAL:
            return key["answer"] == answer
        case QuestionClass.GOAL:
            return isinstance(answer, str) and reproduces(
                copy, answer, question["text"]
            )


def main() -> None:
    """
    Run one step of the pilot on one repository.
    """
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("step", choices=("run", "draw", "keys", "score"))
    parser.add_argument("repository", choices=("basstler", "krrood"))
    parser.add_argument("copy", type=Path, help="the throwaway copy's root")
    parser.add_argument("folder", type=Path, help="where the runs are kept")
    parser.add_argument("--python", type=Path, help="krrood's interpreter")
    parser.add_argument("--output", type=Path, help="the file a step writes")
    parser.add_argument("--questions", type=Path)
    parser.add_argument("--keys", type=Path)
    parser.add_argument("--answers", type=Path)
    options = parser.parse_args()
    copy = (
        basstler_copy(options.copy)
        if options.repository == "basstler"
        else krrood_copy(options.copy, options.python)
    )
    pilot = Pilot(copy=copy, folder=PilotFolder(options.folder))
    match options.step:
        case "run":
            pilot.run_unchanged()
        case "draw":
            write(
                options.output,
                [
                    asdict(drawn.question)
                    | {"text": drawn.question.text.replace(str(copy.root), "<copy>")}
                    for drawn in pilot.draw().draw()
                ],
            )
        case "keys":
            write(options.output, list(pilot.keys()))
        case "score":
            questions, keys, answers = (
                {entry["identifier"]: entry for entry in read(file)}
                for file in (options.questions, options.keys, options.answers)
            )
            write(
                options.output,
                [
                    {
                        "identifier": identifier,
                        "result": "don't know"
                        if answer["answer"] is None
                        else "right"
                        if is_right(
                            questions[identifier],
                            keys[identifier],
                            answer["answer"],
                            copy,
                        )
                        else "wrong",
                    }
                    for identifier, answer in answers.items()
                    if identifier.startswith(copy.name)
                ],
            )


def read(file: Path) -> Any:
    """
    The content of a JSON file.
    """
    return json.loads(file.read_text(encoding="utf-8"))


def write(file: Path, content: object) -> None:
    """
    Write a JSON file.
    """
    file.write_text(json.dumps(content, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
