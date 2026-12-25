"""
What a test shows about a change, from how it ended on the code before and after it.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import Path, PurePosixPath

from basstler.own_tests.change import FunctionSource
from basstler.own_tests.side import CaseRecord, ProbeEvent, RunRecord, TestError
from basstler.text_file import TextFile


class Label(StrEnum):
    """
    The only things the tool says about a test, the most telling first.
    """

    DIFFERENT = "Different"
    RAISED_BEFORE = "Raised before"
    NEW = "New"
    NOT_KNOWN = "Not known"
    NO_DIFFERENCE_SEEN = "No difference seen"


@dataclass(frozen=True, kw_only=True)
class Verdict:
    """
    What one case of a test shows.
    """

    label: Label
    """
    Which of the labels fits.
    """

    reason: str = ""
    """
    What is missing before the change, or why nothing is known.
    """

    check: str = ""
    """
    The code of the check that came out differently, or the function that raised.
    """

    subject: str = ""
    """
    The part of the check whose value is shown, empty when it is all of it.
    """

    before: str = ""
    """
    What the check saw before the change, or the error raised there.
    """

    after: str = ""
    """
    What the check saw after the change.
    """


# %% words by which a program says it does not know something


class AbsencePhrase(StrEnum):
    """
    What Python and command lines say about a thing they do not have.
    """

    MODULE = "No module named"
    IMPORT = "cannot import name"
    ARGUMENT = "unexpected keyword argument"
    TOO_MANY = "positional argument"
    MEMBER = "is not a valid"
    ATTRIBUTE = "has no attribute"
    PATCHED = "does not have the attribute"
    COMMAND = "Unknown command"
    NO_COMMAND = "No such command"
    CHOICE = "invalid choice"
    OPTION = "Unknown option"
    NO_OPTION = "No such option"
    ARGUMENTS = "unrecognized arguments"
    SCRIPT = "can't open file"
    PROGRAM = "command not found"

    @classmethod
    def in_errors(cls) -> tuple[AbsencePhrase, ...]:
        """
        :return: Those of the errors Python raises where a test uses the thing.
        """
        return cls.MODULE, cls.IMPORT, cls.ARGUMENT, cls.TOO_MANY, cls.MEMBER

    @classmethod
    def in_patching(cls) -> tuple[AbsencePhrase, ...]:
        """
        :return: Those of replacing an attribute for the time of a test.
        """
        return cls.ATTRIBUTE, cls.PATCHED

    @classmethod
    def in_output(cls) -> tuple[AbsencePhrase, ...]:
        """
        :return: Those a program prints.
        """
        others = (*cls.in_errors()[1:], *cls.in_patching())
        return tuple(phrase for phrase in cls if phrase not in others)

    @classmethod
    def missing_in(cls, *, text: str, phrases: tuple[AbsencePhrase, ...]) -> str:
        """
        :return: What the first line of *text* with one of *phrases* says is missing,
            empty when there is none.
        """
        for line in text.splitlines():
            for phrase in phrases:
                if phrase in line:
                    return phrase.missing_thing(line=line.strip(" │|"))
        return ""

    def missing_thing(self, *, line: str) -> str:
        """
        :param line: A line saying this phrase.
        :return: The thing it says is missing.
        """
        before, _, after = line.partition(self)
        name = after.partition("'")[2].partition("'")[0]
        callee = before.split("()")[0] + "()"
        if self is AbsencePhrase.MODULE:
            return f"the module {name}"
        if self is AbsencePhrase.ARGUMENT:
            return f"the argument {name} of {callee}"
        if self is AbsencePhrase.TOO_MANY:
            return f"the way {callee} is called"
        if self is AbsencePhrase.MEMBER:
            return f"the value {before.strip()} of {after.strip()}"
        if self in AbsencePhrase.in_patching() and name:
            owner = before.replace("'", " ").strip(" <>").split(" ")[-1]
            return f"{owner.rpartition('.')[2]}.{name}"
        return line[:200]


# %% the source of a check


@dataclass(frozen=True, kw_only=True)
class CheckSource:
    """
    The tests' code around one line that checks something.
    """

    statement: ast.stmt | None
    """
    The innermost statement over the line, ``None`` when there is none.
    """

    expected_error: str
    """
    The error the statement around it expects, as code.
    """

    @classmethod
    def at(cls, *, path: Path, line: int) -> CheckSource:
        """
        :param path: The file of the tests.
        :return: The code around *line*.
        """
        around = [
            node
            for node in ast.walk(ast.parse(TextFile(path=path).read()))
            if isinstance(node, ast.stmt)
            and node.lineno <= line <= (node.end_lineno or node.lineno)
        ]
        expected = [
            ast.unparse(call.args[0])
            for node in around
            if isinstance(node, ast.With)
            for call in (item.context_expr for item in node.items)
            if isinstance(call, ast.Call)
            and ast.unparse(call.func).endswith("raises")
            and call.args
        ]
        return cls(
            statement=around[-1] if around else None,
            expected_error=expected[-1] if expected else "",
        )

    @property
    def is_assertion(self) -> bool:
        """
        Whether it is an ``assert``.
        """
        return isinstance(self.statement, ast.Assert)

    @property
    def text(self) -> str:
        """
        The check as code.
        """
        if self.statement is None:
            return ""
        shown = self.statement.test if self.is_assertion else self.statement
        return ast.unparse(shown)

    @property
    def comparison(self) -> ast.Compare | None:
        """
        The one comparison it consists of, ``None`` for anything else.
        """
        if not self.is_assertion:
            return None
        test = self.statement.test
        return test if isinstance(test, ast.Compare) and len(test.ops) == 1 else None

    @property
    def side_texts(self) -> tuple[str, ...]:
        """
        Both sides of its comparison as code, empty without one.
        """
        if self.comparison is None:
            return ()
        sides = (self.comparison.left, *self.comparison.comparators)
        return tuple(ast.unparse(side) for side in sides)

    def held_in(self, *, run: CaseRecord) -> list[ProbeEvent]:
        """
        :return: Each time this assertion held in a run.
        """
        return [
            one
            for one in run.held
            if self.statement
            and one.line == self.statement.lineno
            and ast.unparse(ast.parse(f"({one.check})").body[0]) == self.text
        ]


# %% the values of a check


@dataclass(frozen=True, kw_only=True)
class CheckValues:
    """
    The values an assertion saw, apart where it compares two.
    """

    text: str
    """
    All of it as text.
    """

    sides: tuple[str, ...]
    """
    The values left and right of the comparison, empty for another assertion.
    """

    @classmethod
    def seen(cls, *, text: str, compared: tuple[str, ...]) -> CheckValues:
        """
        :param text: Pytest's explanation of the check.
        :param compared: The operator and both values, when it compares two.
        :return: What the check saw.
        """
        operator, *sides = compared or ("",)
        return cls(
            text=f" {operator} ".join(sides)
            or "\n".join(line.strip() for line in text.splitlines()),
            sides=tuple(sides),
        )


# %% one case


@dataclass(frozen=True, kw_only=True)
class CaseComparison:
    """
    One case of a test on both sides.
    """

    test: FunctionSource
    """
    The test function.
    """

    before: tuple[CaseRecord | None, ...]
    """
    Its runs on the code before the change, ``None`` where a run lacks it.
    """

    after: tuple[CaseRecord | None, ...]
    """
    Its runs on the code after the change.
    """

    unfinished: str
    """
    Why pytest did not come to its end on one side, empty when it did.
    """

    not_loaded: TestError | None
    """
    Why the test's file did not load before the change.
    """

    not_loaded_after: TestError | None
    """
    Why it did not load after the change.
    """

    root: Path
    """
    A copy of the project after the change, to read the tests' code from.
    """

    added_files: frozenset[PurePosixPath]
    """
    The files only the code after the change has.
    """

    @staticmethod
    def unknown(reason: str) -> Verdict:
        """
        :return: That nothing is known, and why.
        """
        return Verdict(label=Label.NOT_KNOWN, reason=reason)

    def verdict(self) -> Verdict:
        """
        :return: The one label that fits.
        """
        ends = [run.outcome if run else "" for run in self.after]
        if set(ends) != {"passed"}:
            return self.unknown(self.reason_after(ends=ends))
        if self.not_loaded:
            return self.not_loaded_verdict(error=self.not_loaded)
        if None in self.before:
            if self.unfinished:
                return self.unknown(f"Before the change: {self.unfinished}.")
            return Verdict(
                label=Label.NEW,
                reason="the value this case is made from",
                after=self.holds_after(),
            )
        if {run.outcome for run in self.before} == {"passed"}:
            names = [
                need
                for need in self.before[0].needs
                if not need.startswith("the file ")
            ]
            if names:
                return Verdict(
                    label=Label.NEW, reason=names[0], after=self.holds_after()
                )
            return Verdict(label=Label.NO_DIFFERENCE_SEEN)
        failures = [run for run in self.before if run.outcome == "failed"]
        if not failures:
            return self.unknown(
                f"Before the change: {self.unfinished or 'it was skipped'}."
            )
        needs = failures[0].needs
        if needs:
            return Verdict(label=Label.NEW, reason=needs[0], after=self.holds_after())
        if len({self.ending_of(run=run) for run in self.before}) > 1:
            return self.unknown("Two runs on the code before the change disagree.")
        return self.failure_verdict(run=failures[0], error=failures[0].error)

    def reason_after(self, *, ends: list[str]) -> str:
        """
        :return: Why the runs after the change tell nothing.
        """
        if len(set(ends)) > 1:
            return "Two runs on the code after the change disagree."
        if ends[0] == "failed":
            error = self.after[0].error
            if error.type == "TestTooSlow":
                return "After the change: out of time."
            return f"It fails after the change here too: {self.error_text(error=error)}"
        if ends[0] == "skipped":
            return "It is skipped here."
        if self.not_loaded_after:
            return (
                "Its file does not load after the change: "
                f"{self.error_text(error=self.not_loaded_after)}"
            )
        return f"After the change: {self.unfinished or 'pytest finds no such test'}."

    @staticmethod
    def ending_of(*, run: CaseRecord) -> tuple[str, str, str]:
        """
        :return: What two runs of one side have to agree on: the outcome, the place and
            the words of the error, in any order, as a set has none.
        """
        error = run.error
        if error is None:
            return run.outcome, "", ""
        place = (
            f"{error.frames[-1].path}:{error.frames[-1].line}" if error.frames else ""
        )
        words = " ".join(error.compared) or error.message
        for mark in "[](){},'\"":
            words = words.replace(mark, " ")
        return run.outcome, place, " ".join(sorted(words.split()))

    @staticmethod
    def error_text(*, error: TestError) -> str:
        """
        :return: The error in one line, as Python prints it.
        """
        first = next((line for line in error.message.splitlines() if line.strip()), "")
        return f"{error.type}: {first}"[:300] if first else error.type

    # %% what is missing

    def not_loaded_verdict(self, *, error: TestError) -> Verdict:
        """
        :return: What a test file that does not load before the change shows.
        """
        missing = self.missing_in(error=error)
        if missing:
            return Verdict(label=Label.NEW, reason=missing, after=self.holds_after())
        return self.unknown(
            "Its file does not load on the code before the change: "
            f"{self.error_text(error=error)}"
        )

    def missing_in(self, *, error: TestError) -> str:
        """
        :return: The thing whose absence is what *error* says, empty when it says
            something else.
        """
        if error.type == "NameMissing":
            return error.missing
        if self.is_added(path=error.file_name):
            return f"the file {PurePosixPath(error.file_name).name}"
        is_in_test = not error.frames or error.frames[-1].is_test
        if error.type in ("ModuleNotFoundError", "ImportError"):
            return AbsencePhrase.missing_in(
                text=error.message, phrases=AbsencePhrase.in_errors()
            )
        if not is_in_test or error.type in ("AssertionError", "Failed"):
            return ""
        if error.is_missing_in_code:
            return error.missing
        if error.raised_by.endswith(("_pytest/monkeypatch.py", "unittest/mock.py")):
            return AbsencePhrase.missing_in(
                text=error.message, phrases=AbsencePhrase.in_patching()
            )
        return AbsencePhrase.missing_in(
            text=error.message, phrases=AbsencePhrase.in_errors()
        )

    def is_added(self, *, path: str) -> bool:
        """
        :return: Whether *path* is a file only the code after the change has.
        """
        return any(
            path.endswith(f"/{added.as_posix()}") or path == added.as_posix()
            for added in self.added_files
        )

    def missing_in_output(self, *, run: CaseRecord) -> str:
        """
        :return: The line by which a program told that it lacks something, which it did
            not say after the change.
        """
        said_after = "\n".join(text for one in self.after if one for text in one.said)
        for text in (*run.said, run.error.message if run.error else ""):
            line = AbsencePhrase.missing_in(
                text=text, phrases=AbsencePhrase.in_output()
            )
            if line and line not in said_after:
                return line
        return ""

    # %% a failure before the change

    def failure_verdict(self, *, run: CaseRecord, error: TestError) -> Verdict:
        """
        :param run: A run before the change.
        :param error: Its error.
        :return: What the failure shows, given that the case passes after the change.
        """
        if error.type == "TestTooSlow":
            return self.unknown("Before the change: out of time.")
        missing = self.missing_in(error=error) or self.missing_in_output(run=run)
        if missing:
            return Verdict(label=Label.NEW, reason=missing, after=self.holds_after())
        child = self.failed_program(run=run)
        if child:
            return self.unknown(f"A child process failed before the change: {child}")
        moved = self.moved_parameters(run=run)
        if moved:
            return self.unknown(
                f"`{moved}` takes other arguments by position before the change, so the "
                "test hands it something else than it means."
            )
        if not error.frames:
            return self.unknown(self.stopped_early(error=error))
        frame = error.frames[-1]
        source = CheckSource.at(path=self.root / frame.path, line=frame.line)
        if error.phase == "call" and frame.is_test:
            if error.type in ("AssertionError", "Failed"):
                return self.check_verdict(run=run, error=error, source=source)
        if frame.is_test:
            return self.unknown(self.stopped_early(error=error))
        return self.raised_verdict(error=error)

    def moved_parameters(self, *, run: CaseRecord) -> str:
        """
        :return: A function the test names whose parameters are not at the places they
            have after the change, if any.
        """
        after = self.after[0].parameters
        return next(
            (
                name
                for name, taken in run.parameters.items()
                if name in after
                and any(
                    old != new for old, new in zip(taken, after[name], strict=False)
                )
            ),
            "",
        )

    @classmethod
    def stopped_early(cls, *, error: TestError) -> str:
        """
        :return: That a test did not reach its check before the change.
        """
        return (
            "Before the change it stops before its own check: "
            f"{cls.error_text(error=error)}"
        )

    def failed_program(self, *, run: CaseRecord) -> str:
        """
        :return: The project's program that fails only before the change, if any.
        """
        after = {
            self.command_text(child=child)
            for one in self.after
            if one
            for child in one.failed_children
        }
        for child in run.failed_children:
            text = self.command_text(child=child)
            if text not in after and self.is_own_program(child=child):
                return text
        return ""

    @staticmethod
    def command_text(*, child: ProbeEvent) -> str:
        """
        :return: A child process's command and status, without the directories.
        """
        words = [word.rpartition("/")[2][:60] for word in child.command[:6]]
        return f"`{' '.join(words)}` ended with {child.status}"

    @staticmethod
    def is_own_program(*, child: ProbeEvent) -> bool:
        """
        :return: Whether the process ran code that may belong to the project, not git.
        """
        program = child.command[0].rpartition("/")[2]
        return program.startswith(("python", "bash", "sh", "uv")) or any(
            "<project>/" in word for word in child.command[:2]
        )

    def raised_verdict(self, *, error: TestError) -> Verdict:
        """
        :return: What an error raised in the code before the change shows.
        """
        if error.is_missing_in_tests:
            return self.unknown(
                "The code before the change asks the test's stand-in for "
                f"`{error.missing}`, which it does not have."
            )
        if error.type == "TypeError" and " argument" in error.message:
            return self.unknown(
                "The code before the change makes a call that does not fit what the "
                f"test hands it: {self.error_text(error=error)}"
            )
        if error.type in ("SystemExit", "KeyboardInterrupt"):
            return self.unknown("The program ended itself before the change.")
        callers = [frame for frame in error.frames if frame.is_test]
        expected = ""
        if callers:
            expected = CheckSource.at(
                path=self.root / callers[-1].path, line=callers[-1].line
            ).expected_error
        return Verdict(
            label=Label.RAISED_BEFORE,
            check=f"{error.frames[-1].function} in {error.frames[-1].path}",
            before=self.error_text(error=error),
            after=f"raises {expected}" if expected else self.holds_after(),
        )

    def check_verdict(
        self, *, run: CaseRecord, error: TestError, source: CheckSource
    ) -> Verdict:
        """
        :param source: The tests' code that failed.
        :return: What a check that fails before the change shows.
        """
        if "_pytest/raises" in error.raised_by:
            return Verdict(
                label=Label.DIFFERENT,
                check=source.text.splitlines()[0],
                before="no error"
                if "DID NOT RAISE" in error.message
                else error.message,
                after=f"raises {source.expected_error}",
            )
        if not source.is_assertion:
            return Verdict(
                label=Label.DIFFERENT,
                check=source.text.splitlines()[0],
                before=error.message,
                after="does not happen",
            )
        passed_before = len(source.held_in(run=run))
        held = source.held_in(run=self.after[0])
        if not held:
            return self.unknown(
                "The check that fails before the change is not reached after it."
            )
        named = [path for path in self.added_files if path.as_posix() in error.message]
        if named:
            return Verdict(
                label=Label.NEW,
                reason=f"the file {named[0].as_posix()}",
                after=self.holds_after(),
            )
        same = held[min(passed_before, len(held) - 1)]
        old = CheckValues.seen(
            text=error.message.removeprefix("assert "), compared=error.compared
        )
        new = CheckValues.seen(text=same.values, compared=same.compared)
        changed = [
            (text, *values)
            for text, *values in zip(
                source.side_texts, old.sides, new.sides, strict=False
            )
            if values[0] != values[1]
        ]
        if len(changed) != 1:
            changed = [("", old.text, new.text)]
        subject, before, after = changed[0]
        return Verdict(
            label=Label.DIFFERENT,
            check=source.text,
            subject=subject,
            before=before,
            after=after,
        )

    def holds_after(self) -> str:
        """
        :return: The last check that holds after the change, with what it saw.
        """
        held = self.after[0].held if self.after and self.after[0] else []
        if not held:
            return ""
        parsed = ast.parse(f"assert ({held[-1].check})").body[0]
        source = CheckSource(statement=parsed, expected_error="")
        operator, *sides = held[-1].compared or ("",)
        if operator == "==" and source.side_texts:
            return f"{source.side_texts[0]}\nis {sides[0]}"
        return f"This holds: {source.text}"


# %% one test function


@dataclass(frozen=True, kw_only=True)
class TestVerdict:
    """
    What one test function shows, from all its cases.
    """

    __test__ = False

    test: FunctionSource
    """
    The test function.
    """

    verdicts: Mapping[str, Verdict]
    """
    What each case shows, by pytest's name for it.
    """

    @cached_property
    def shown_case(self) -> str:
        """
        The first case with the most telling label.
        """
        order = list(Label)
        return min(
            self.verdicts, key=lambda case: order.index(self.verdicts[case].label)
        )

    @property
    def verdict(self) -> Verdict:
        """
        What the shown case shows.
        """
        return self.verdicts[self.shown_case]

    @property
    def cases_alike(self) -> int:
        """
        How many cases have the shown label.
        """
        return sum(one.label is self.verdict.label for one in self.verdicts.values())


@dataclass(frozen=True, kw_only=True)
class SideRuns:
    """
    The runs of all tests on both sides.
    """

    before: tuple[RunRecord, ...]
    """
    Those on the code before the change.
    """

    after: tuple[RunRecord, ...]
    """
    Those on the code after the change.
    """

    def cases_of(self, *, test: FunctionSource) -> tuple[str, ...]:
        """
        :return: Pytest's names of the test's cases, just the test's own when no run
            has any.
        """
        found = {
            case: None
            for run in (*self.after, *self.before)
            for case in run.cases
            if case.partition("[")[0] == test.test_identifier
        }
        return tuple(found) or (test.test_identifier,)

    def verdicts(
        self,
        *,
        tests: tuple[FunctionSource, ...],
        root: Path,
        added_files: frozenset[PurePosixPath],
    ) -> Iterator[TestVerdict]:
        """
        :param root: A copy of the project after the change.
        :param added_files: The files only the code after the change has.
        :return: What each test shows.
        """
        for test in tests:
            path = test.path.as_posix()
            before = [one for one in self.before if test.test_identifier in one.tests]
            after = [one for one in self.after if test.test_identifier in one.tests]
            unfinished = [
                reason
                for run in (*after, *before)
                for directory, reason in run.unfinished.items()
                if test.path.is_relative_to(directory)
            ]
            yield TestVerdict(
                test=test,
                verdicts={
                    case: CaseComparison(
                        test=test,
                        before=tuple(run.cases.get(case) for run in before),
                        after=tuple(run.cases.get(case) for run in after),
                        unfinished=unfinished[0] if unfinished else "",
                        not_loaded=before[0].not_loaded.get(path),
                        not_loaded_after=after[0].not_loaded.get(path),
                        root=root,
                        added_files=added_files,
                    ).verdict()
                    for case in self.cases_of(test=test)
                },
            )
