"""
Records, inside every process a test starts, the calls of the repository's functions as
a tree.

.. note:: Copied into the tested environment and started there before anything else, so it
    needs the standard library alone.
"""

from __future__ import annotations

import atexit
import inspect
import json
import os
import sys
import time
import uuid
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from types import CodeType, FrameType
from typing import Any

# %% the names shared with what reads the recording


class RecorderVariable(StrEnum):
    """
    The environment variables the recorded processes read.
    """

    DIRECTORY = "BASSTLER_FLOWS_DIRECTORY"
    """
    The directory holding the settings, which every process writes into.
    """

    TEST = "BASSTLER_FLOWS_TEST"
    """
    The test that is running when a process is started.
    """


class RecordingFile(StrEnum):
    """
    The files of a recording's directory.
    """

    SETTINGS = "settings.json"
    OUTCOMES = "outcomes.json"
    CALLS_SUFFIX = ".calls"


class StepKind(StrEnum):
    """
    What one node of a call tree stands for.
    """

    FUNCTION = "function"
    """
    A function or method of the repository that ran.
    """

    CALLBACK = "callback"
    """
    A function or loop written inside the named one, run by the code it was handed to.
    """

    PROGRAM = "program"
    """
    A program that was started.
    """

    LOADING = "loading"
    """
    The loading of modules, which can run functions itself.
    """

    PREPARATION = "preparation"
    """
    What ran for the test's fixtures rather than for the test.
    """


class PlainProgram(StrEnum):
    """
    The programs whose arguments tell what they do.
    """

    PYTHON = "python"
    GIT = "git"
    BASH = "bash"


class ModuleName(StrEnum):
    """
    The names Python gives the code of a module.
    """

    CODE = "<module>"
    MAIN = "__main__"


class SourcePart(StrEnum):
    """
    The parts of a path that tell a package's source from its tests.
    """

    PACKAGES = "packages"
    SOURCE = "src"


NESTED_CODE_MARK = ".<locals>"
"""
What follows the function's name in the qualified name of code within it.
"""

UNNAMED_CODE_END = ">"
"""
What ends the name of code outside any function, such as a field's default written as a
lambda, which belongs to whoever runs it.
"""

MONITORING_TOOL = 4
"""
The identifier :mod:`sys.monitoring` knows the recorder by; coverage and debuggers use
lower ones.
"""

# %% the tree


@dataclass(eq=False)
class RecordedStep:
    """
    One node of a call tree: every call of one function made by the same caller node.
    """

    kind: StepKind
    """
    What it stands for.
    """

    name: str
    """
    The function's file and qualified name, or the words a program was started with.
    """

    starts: list[int] = field(default_factory=lambda: [time.monotonic_ns()])
    """
    When it ran, on the clock every process of the computer shares: every time for a
    program, the first time for anything else.
    """

    line: int = 0
    """
    The line of the calling function that first called it, zero when nothing did.
    """

    count: int = 1
    """
    How often it ran.
    """

    test: str = ""
    """
    The test it ran for.
    """

    children: dict[tuple[StepKind, str], RecordedStep] = field(default_factory=dict)
    """
    What it called, in the order each was first called.
    """

    def to_json(self) -> dict[str, Any]:
        """
        :return: The node and what it called.
        """
        return {
            "kind": self.kind,
            "name": self.name,
            "starts": self.starts,
            "line": self.line,
            "count": self.count,
            "children": [child.to_json() for child in self.children.values()],
        }


# %% the words of a started program


@dataclass(frozen=True)
class ProgramWords:
    """
    The words a program was started with, shortened to those that tell what it does.
    """

    words: tuple[str, ...]
    """
    The program and its arguments.
    """

    def label(self) -> str:
        """
        :return: The program's name and the words naming its command, without paths and
            options, which differ from run to run.
        """
        if not self.words:
            return ""
        program = os.path.basename(self.words[0])
        arguments = self.words[1:]
        if program.startswith(PlainProgram.PYTHON):
            return self.python_label(arguments)
        if program == PlainProgram.GIT:
            return self.git_label(arguments)
        if program == PlainProgram.BASH and arguments:
            return f"{program} {os.path.basename(arguments[0].split()[0])}"
        return program

    @staticmethod
    def python_label(arguments: tuple[str, ...]) -> str:
        """
        :return: The module or script Python runs, and the command given to it.
        """
        if arguments[:1] == ("-m",):
            named = [
                word for word in arguments[1:4] if word.replace("-", "").isidentifier()
            ]
            module = arguments[1] if len(arguments) > 1 else ""
            commands = [word for word in named if word != module][:2]
            return " ".join((PlainProgram.PYTHON, "-m", module, *commands))
        if arguments and not arguments[0].startswith("-"):
            return f"{PlainProgram.PYTHON} {os.path.basename(arguments[0])}"
        return PlainProgram.PYTHON

    @staticmethod
    def git_label(arguments: tuple[str, ...]) -> str:
        """
        :return: ``git`` and its subcommand.
        """
        remaining = iter(arguments)
        for word in remaining:
            if word in ("-C", "-c"):
                next(remaining, None)
            elif not word.startswith("-"):
                return f"{PlainProgram.GIT} {word}"
        return PlainProgram.GIT


# %% the recorder


@dataclass(eq=False)
class CallRecorder:
    """
    What one process calls, and, as a pytest plugin, the test it calls it for and how
    each test ended.
    """

    directory: Path = Path()
    """
    The recording's directory.
    """

    root: str = ""
    """
    The repository's root, ending in a separator; empty until started.
    """

    sampled_files: frozenset[str] = frozenset()
    """
    The test files of which only the first :attr:`sample_size` tests run.
    """

    sample_size: int = 0
    """
    How many test functions run of a sampled file.
    """

    test: str = ""
    """
    The test that runs now, empty while none does.
    """

    trees: dict[str, RecordedStep] = field(default_factory=dict)
    """
    The root of what this process ran for each test.
    """

    root_step: RecordedStep | None = None
    """
    What a call without a calling function of the repository belongs to.
    """

    names: dict[int, tuple[CodeType, str]] = field(default_factory=dict)
    """
    Each code object of the repository met so far with the name of the function it
    belongs to, by its identity, as hashing code is slow.
    """

    running: dict[int, RecordedStep] = field(default_factory=dict)
    """
    The node of each running frame, by the frame's identity.
    """

    outcomes: dict[str, str] = field(default_factory=dict)
    """
    How each test ended.
    """

    seconds: dict[str, float] = field(default_factory=dict)
    """
    How long each test took.
    """

    # %% starting and writing

    def start(self) -> None:
        """
        Begin recording this process where the environment asks for it, once however
        often it is called.
        """
        directory = os.environ.get(RecorderVariable.DIRECTORY)
        if not directory or self.root:
            return
        self.directory = Path(directory)
        settings = json.loads(
            (self.directory / RecordingFile.SETTINGS).read_text(encoding="utf-8")
        )
        self.root = settings["root"] + os.sep
        self.sampled_files = frozenset(settings["sampled_files"])
        self.sample_size = settings["sample_size"]
        self.enter(os.environ.get(RecorderVariable.TEST, ""))
        monitoring = sys.monitoring
        monitoring.use_tool_id(MONITORING_TOOL, "basstler flows")
        event = monitoring.events.PY_START
        monitoring.register_callback(MONITORING_TOOL, event, self.record_start)
        monitoring.set_events(MONITORING_TOOL, event)
        sys.addaudithook(self.record_event)
        atexit.register(self.write_calls)

    def enter(self, test: str) -> None:
        """
        Record what runs from here on, in every program started too, for *test*.
        """
        self.test = test
        os.environ[RecorderVariable.TEST] = test
        if test not in self.trees:
            self.trees[test] = RecordedStep(
                StepKind.PROGRAM,
                ProgramWords(tuple(sys.orig_argv)).label(),
                test=test,
            )
        self.root_step = self.trees[test]

    def write_calls(self) -> None:
        """
        Write what this process ran for each test.
        """
        content = {
            "trees": {
                test: tree.to_json() for test, tree in self.trees.items() if test
            },
        }
        path = self.directory / f"{uuid.uuid4().hex}{RecordingFile.CALLS_SUFFIX}"
        sys.setrecursionlimit(max(sys.getrecursionlimit(), 10_000))
        path.write_text(json.dumps(content), encoding="utf-8")

    # %% calls

    def record_start(self, code: CodeType, offset: int) -> object:
        """
        Add the call that just started to the tree.

        :return: What tells the interpreter to stop reporting code outside the
            repository.
        """
        known = self.names.get(id(code))
        if known is None:
            if not self.is_source(code.co_filename):
                return sys.monitoring.DISABLE
            known = code, self.function_name(code)
            self.names[id(code)] = known
        frame = sys._getframe(1)
        if not self.test:
            self.running.pop(id(frame), None)
            return None
        name = known[1]
        caller, line = self.calling_step(frame)
        if not code.co_flags & inspect.CO_NEWLOCALS:
            self.running[id(frame)] = self.loading_step(code, frame, caller, line)
            return None
        is_nested = NESTED_CODE_MARK in code.co_qualname
        is_unnamed = name.endswith(UNNAMED_CODE_END)
        if is_unnamed or (is_nested and caller.name == name):
            self.running[id(frame)] = caller
            return None
        kind = StepKind.CALLBACK if is_nested else StepKind.FUNCTION
        self.running[id(frame)] = self.child(caller, kind, name, line)
        return None

    def is_source(self, path: str) -> bool:
        """
        :return: Whether *path* is a source file of one of the repository's packages.
        """
        if not path.startswith(self.root):
            return False
        parts = path.removeprefix(self.root).split(os.sep)
        return (
            len(parts) > 3
            and parts[0] == SourcePart.PACKAGES
            and parts[2] == SourcePart.SOURCE
        )

    def function_name(self, code: CodeType) -> str:
        """
        :return: The file and qualified name of the function *code* belongs to, that of
            the outermost one for code within a function.
        """
        path = code.co_filename.removeprefix(self.root).replace(os.sep, "/")
        return f"{path}::{code.co_qualname.partition(NESTED_CODE_MARK)[0]}"

    def calling_step(self, frame: FrameType) -> tuple[RecordedStep, int]:
        """
        :return: The node that called *frame*, the root when no function of the
            repository did, and the line it was called from.
        """
        caller = frame.f_back
        while caller is not None:
            if id(caller.f_code) in self.names:
                step = self.running.get(id(caller))
                if step is not None and step.test == self.test:
                    return step, caller.f_lineno or 0
            caller = caller.f_back
        return self.root_step, 0

    def loading_step(
        self, code: CodeType, frame: FrameType, caller: RecordedStep, line: int
    ) -> RecordedStep:
        """
        :return: The node of a module's or class's own code: the program's when it is
            the module started, otherwise the loading of modules by *caller*.
        """
        if code.co_name == ModuleName.CODE:
            if frame.f_globals.get("__name__") == ModuleName.MAIN:
                return self.root_step
        elif caller.kind in (StepKind.FUNCTION, StepKind.CALLBACK):
            return caller
        if caller.kind is StepKind.LOADING:
            return caller
        return self.child(caller, StepKind.LOADING, "", line)

    def child(
        self, caller: RecordedStep, kind: StepKind, name: str, line: int
    ) -> RecordedStep:
        """
        :return: The node of *caller* for *name*, added if this is its first call.
        """
        known = caller.children.get((kind, name))
        if known is not None:
            known.count += 1
            if kind is StepKind.PROGRAM:
                known.starts.append(time.monotonic_ns())
            return known
        step = RecordedStep(kind, name, line=line, test=self.test)
        caller.children[kind, name] = step
        return step

    # %% programs

    def record_event(self, event: str, arguments: tuple[Any, ...]) -> None:
        """
        Add a program that is started to the tree.
        """
        if event != "subprocess.Popen" or not self.test:
            return
        words = arguments[1]
        parts = (words,) if isinstance(words, str | bytes | os.PathLike) else words
        label = ProgramWords(tuple(os.fsdecode(part) for part in parts)).label()
        caller, line = self.calling_step(sys._getframe(1))
        self.child(caller, StepKind.PROGRAM, label, line)

    # %% the pytest plugin

    def pytest_collection_modifyitems(self, config: Any, items: list[Any]) -> None:
        """
        Keep the first test functions alone of each sampled file, each with its first
        parameters.
        """
        kept, functions = [], {}
        for item in items:
            path = item.nodeid.partition("::")[0]
            if path not in self.sampled_files:
                kept.append(item)
                continue
            names = functions.setdefault(path, set())
            name = item.nodeid.partition("[")[0]
            if name not in names and len(names) < self.sample_size:
                names.add(name)
                kept.append(item)
        items[:] = kept

    def pytest_runtest_setup(self, item: Any) -> None:
        """
        Record what the test's fixtures run as its preparation.
        """
        self.enter(item.nodeid)
        self.root_step = self.child(
            self.trees[item.nodeid], StepKind.PREPARATION, "", 0
        )

    def pytest_runtest_call(self, item: Any) -> None:
        """
        Record what runs from here on for the test itself.
        """
        self.enter(item.nodeid)

    def pytest_runtest_teardown(self, item: Any) -> None:
        """
        Record nothing while the test's fixtures are cleared up.
        """
        self.enter("")

    def pytest_runtest_logreport(self, report: Any) -> None:
        """
        Keep how the test ended, by its first phase that did not pass, and how long it
        took.
        """
        if self.outcomes.get(report.nodeid, "passed") == "passed":
            self.outcomes[report.nodeid] = report.outcome
        self.seconds[report.nodeid] = (
            self.seconds.get(report.nodeid, 0) + report.duration
        )

    def pytest_sessionfinish(self, session: Any) -> None:
        """
        Write how the tests ended; a process running a share of them for another writes
        its calls instead, as it is stopped before it exits.
        """
        if "workerinput" in vars(session.config):
            self.write_calls()
            atexit.unregister(self.write_calls)
            return
        (self.directory / RecordingFile.OUTCOMES).write_text(
            json.dumps({"outcomes": self.outcomes, "seconds": self.seconds}),
            encoding="utf-8",
        )


RECORDER = CallRecorder()
"""
The recorder of this process, idle until started.
"""


def pytest_configure(config: Any) -> None:
    """
    Hand pytest the recorder as a plugin.
    """
    config.pluginmanager.register(RECORDER, "basstler-flows-recorder")
