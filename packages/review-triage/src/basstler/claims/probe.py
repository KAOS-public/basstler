"""
Records, inside the processes of a suite, which lines of the changed files each test
runs, and how each test ends.

.. note:: Copied into a suite's environment and started there before anything else, so
    it needs the standard library alone.
"""

from __future__ import annotations

import atexit
import builtins
import importlib.util
import inspect
import json
import math
import os
import signal
import sys
import time
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from types import CodeType, ModuleType, TracebackType
from typing import Any


class ProbeVariable(StrEnum):
    """
    The environment variables a probed suite's processes read.
    """

    DIRECTORY = "BASSTLER_CLAIMS_PROBE_DIRECTORY"
    """
    The directory holding the probe's settings, which every process writes into.
    """

    CONTEXT = "BASSTLER_CLAIMS_PROBE_CONTEXT"
    """
    What the process that starts another was running.
    """


class ProbeFile(StrEnum):
    """
    The files of a probe's directory; those starting with a dot are suffixes.
    """

    SETTINGS = "settings.json"
    OUTCOMES = "outcomes.json"
    LINES = ".lines"


class ContextMark(StrEnum):
    """
    What lines run for when they do not run for one test.
    """

    LOADING = ""
    """
    Loading the suite.
    """

    SHARED_FIXTURE = "fixture "
    """
    The start of the name of a fixture that several tests share.
    """


class FailureSource(StrEnum):
    """
    Parts of the paths of the modules a test's own expectation raises from.
    """

    EXPECTED_EXCEPTION = "_pytest/raises.py"
    OUTCOMES = "_pytest/outcomes.py"
    MOCK = "unittest/mock.py"


MONITORING_TOOL = 4
"""
The identifier :mod:`sys.monitoring` knows the probe by; coverage and debuggers use
lower ones.
"""

SHOWN_CHARACTERS = 4000
"""
How much of a failure's message is kept.
"""

# %% names the code under test lacks


class TestTooSlow(BaseException):
    """
    Raised in a test that runs longer than one may.
    """

    __test__ = False


class NameMissing(Exception):
    """
    Raised when a test uses a name the code it runs on does not have.
    """


@dataclass(eq=False)
class MissingName:
    """
    Stands for a name a test file imports and the code lacks, so the file's other tests
    still run: harmless while the file loads, an error once a test uses it.
    """

    missing_name: str
    """
    The name, with its module.
    """

    def use(self) -> MissingName:
        """
        :return: This name again while files load.
        :raises NameMissing: Once tests run.
        """
        if PROBE.tests_run:
            raise NameMissing(self.missing_name)
        return self

    def __getattr__(self, name: str) -> MissingName:
        """
        :return: The same missing name for any attribute that is not Python's own.
        """
        if name.startswith("__") or name.startswith("pytest"):
            raise AttributeError(name)
        return self.use()

    def __call__(self, *arguments: object, **named: object) -> MissingName:
        """
        :return: The same missing name for what calling it would give.
        """
        return self.use()

    def __getitem__(self, key: object) -> MissingName:
        """
        :return: The same missing name for any of its items.
        """
        return self.use()

    def __iter__(self) -> Iterator[object]:
        """
        :return: No item while files load.
        """
        self.use()
        return iter(())

    def __mro_entries__(self, bases: tuple[object, ...]) -> tuple[type, ...]:
        """
        :return: No base, so a class derived from the name can be defined.
        """
        return ()

    def __eq__(self, other: object) -> bool:
        """
        :return: Whether both are this object, while files load.
        """
        self.use()
        return self is other

    def __hash__(self) -> int:
        """
        :return: The identity, as files may key a mapping by the name.
        """
        return id(self)

    def __instancecheck__(self, instance: object) -> bool:
        """
        :return: That nothing is an instance, while files load.
        """
        self.use()
        return False

    def __bool__(self) -> bool:
        """
        :return: That the name counts as true, while files load.
        """
        self.use()
        return True

    def __str__(self) -> str:
        """
        :return: The name, while files load.
        """
        self.use()
        return self.missing_name


# %% the probe


@dataclass(eq=False)
class Probe:
    """
    What one process runs, and, as a pytest plugin, the test it runs it for and how each
    test ended.
    """

    directory: Path = Path()
    """
    The probe's directory.
    """

    root: str = ""
    """
    The checkout's root, ending in a separator.
    """

    recorded_files: dict[str, str] = field(default_factory=dict)
    """
    The path within the checkout of each file whose lines are recorded, by its full
    path.
    """

    selected_tests: frozenset[str] | None = None
    """
    The tests that run, each named with or without its parameters, ``None`` for all.
    """

    test_directories: tuple[str, ...] = ()
    """
    The names of the directories holding tests.
    """

    seconds_per_test: int = 0
    """
    After how many seconds a test is stopped, zero for never.
    """

    ends_at: float = math.inf
    """
    The time, in seconds since the epoch, after which no further test starts.
    """

    allows_missing_names: bool = False
    """
    Whether a test file importing a name the code lacks still loads.
    """

    tests_run: bool = False
    """
    Whether the files are loaded and tests run now.
    """

    context: str = ContextMark.LOADING
    """
    What runs now.
    """

    lines: dict[str, set[tuple[str, int]]] = field(default_factory=dict)
    """
    The recorded lines run so far, by what they ran for.
    """

    fixtures: dict[str, set[str]] = field(default_factory=dict)
    """
    The contexts of the shared fixtures each test uses.
    """

    shared_fixtures: dict[str, set[str]] = field(default_factory=dict)
    """
    The contexts of the shared fixtures set up so far, by fixture name.
    """

    outcomes: dict[str, dict[str, Any]] = field(default_factory=dict)
    """
    How each test, and each file that did not load, ended, by its identifier.
    """

    failures: dict[str, dict[str, Any]] = field(default_factory=dict)
    """
    The first failure of each test.
    """

    identifier: str = field(default_factory=lambda: uuid.uuid4().hex)
    """
    The stem of the process's own files.
    """

    # %% starting and writing

    def start(self) -> None:
        """
        Begin recording this process where the environment asks for it, once however
        often it is called.
        """
        directory = os.environ.get(ProbeVariable.DIRECTORY)
        if not directory or self.root:
            return
        self.directory = Path(directory)
        settings = json.loads(
            (self.directory / ProbeFile.SETTINGS).read_text(encoding="utf-8")
        )
        self.root = settings["root"] + os.sep
        self.recorded_files = {
            self.root + path: path for path in settings["recorded_files"]
        }
        selected = settings["selected_tests"]
        self.selected_tests = None if selected is None else frozenset(selected)
        self.test_directories = tuple(settings["test_directories"])
        self.allows_missing_names = settings["allows_missing_names"]
        self.seconds_per_test = settings["seconds_per_test"]
        self.ends_at = settings["ends_at"]
        if self.recorded_files:
            self.record_lines()

    def record_lines(self) -> None:
        """
        Record every line of the recorded files from here on.
        """
        self.enter(os.environ.get(ProbeVariable.CONTEXT, ContextMark.LOADING))
        monitoring = sys.monitoring
        monitoring.use_tool_id(MONITORING_TOOL, "basstler claims")

        def record_line(code: CodeType, line: int) -> object:
            """
            Note that the current context runs *line*, or stop watching a file nobody
            asked for.
            """
            path = self.recorded_files.get(code.co_filename)
            if path is None:
                return monitoring.DISABLE
            self.lines[self.context].add((path, line))
            return None

        event = monitoring.events.LINE
        monitoring.register_callback(MONITORING_TOOL, event, record_line)
        monitoring.set_events(MONITORING_TOOL, event)
        atexit.register(self.write_lines)

    def enter(self, context: str) -> None:
        """
        Record what runs from here on, and in every program started, for *context*.
        """
        self.lines.setdefault(context, set())
        self.context = context
        os.environ[ProbeVariable.CONTEXT] = context

    def write_lines(self) -> None:
        """
        Write the lines run so far.
        """
        (self.directory / f"{self.identifier}{ProbeFile.LINES}").write_text(
            json.dumps(
                {
                    "lines": {
                        context: sorted(lines) for context, lines in self.lines.items()
                    },
                    "fixtures": {
                        test: sorted(contexts)
                        for test, contexts in self.fixtures.items()
                    },
                }
            ),
            encoding="utf-8",
        )

    # %% missing names

    def import_allowing_missing_names(self) -> None:
        """
        Let test files import names the code lacks, each standing for a
        :class:`MissingName`.
        """
        original = builtins.__import__

        def lenient_import(name: str, *arguments: Any, **named: Any) -> object:
            """
            Import as Python does, putting stand-ins where the base lacks a name.
            """
            is_statement = len(arguments) == 4
            namespace, _, fromlist, level = (
                arguments if is_statement else (None, None, None, 0)
            )
            importer = str((namespace or {}).get("__file__", ""))
            if level or not self.is_test(importer):
                return original(name, *arguments, **named)
            if fromlist and not self.is_importable(name):
                stand_in = ModuleType(name)
                vars(stand_in).update(
                    {word: MissingName(f"{name}.{word}") for word in fromlist}
                )
                return stand_in
            module = original(name, *arguments, **named)
            if not fromlist or not self.is_own_code(sys.modules[name]):
                return module
            present = {word for word in fromlist or () if hasattr(module, word)}
            for word in set(fromlist or ()) - present - {"*"}:
                setattr(module, word, MissingName(f"{name}.{word}"))
            return module

        builtins.__import__ = lenient_import

    @staticmethod
    def is_importable(name: str) -> bool:
        """
        :return: Whether the module and every package around it exist.
        """
        parts = name.split(".")
        return all(
            importlib.util.find_spec(".".join(parts[: count + 1])) is not None
            for count in range(len(parts))
        )

    def is_own_code(self, module: ModuleType) -> bool:
        """
        :return: Whether *module* is a file of the checkout, not of its environment.
        """
        path = module.__spec__.origin if module.__spec__ else None
        return (
            path is not None
            and path.startswith(self.root)
            and "site-packages" not in path
        )

    def is_test(self, path: str) -> bool:
        """
        :return: Whether the file at *path* belongs to the checkout's tests.
        """
        return path.startswith(self.root) and any(
            part in self.test_directories
            for part in path.removeprefix(self.root).split(os.sep)[:-1]
        )

    def missing_names_of(self, function: object) -> list[str]:
        """
        :return: The missing names the test *function* names itself.
        """
        if inspect.ismethod(function):
            function = function.__func__
        if not inspect.isfunction(function):
            return []
        module_names = function.__globals__
        found = []
        pending = [function.__code__]
        while pending:
            current = pending.pop()
            pending.extend(
                constant
                for constant in current.co_consts
                if isinstance(constant, CodeType)
            )
            for name in current.co_names:
                value = module_names.get(name)
                if type(value) is MissingName:
                    found.append(value.missing_name)
        return found

    # %% failures

    def failure_of(self, error: BaseException, phase: str) -> dict[str, Any]:
        """
        :return: What failed, where, and whether the test's own expectation did.
        """
        places = list(self.places_of(error.__traceback__))
        innermost = places[-1] if places else ("", 0, "")
        in_tests = [place for place in places if self.is_test(place[0])]
        in_checkout = [place for place in places if place[0].startswith(self.root)]
        nearest = in_checkout[-1] if in_checkout else innermost
        kind = type(error).__name__
        expectation = (
            kind == "Failed"
            and FailureSource.EXPECTED_EXCEPTION in innermost[0]
            or kind == "Failed"
            and FailureSource.OUTCOMES in innermost[0]
            or isinstance(error, AssertionError)
            and (self.is_test(nearest[0]) or FailureSource.MOCK in innermost[0])
        )
        missing = error.name if isinstance(error, ImportError | NameError) else None
        if isinstance(error, AttributeError):
            missing = error.name
        if isinstance(error, NameMissing):
            missing = str(error)
        return {
            "phase": phase,
            "exception": kind,
            "message": str(error)[:SHOWN_CHARACTERS]
            if not isinstance(error, NameMissing)
            else str(error),
            "is_own_expectation": bool(expectation),
            "is_raised_in_test": self.is_test(nearest[0]),
            "missing_name": missing,
            "test_line": in_tests[-1][1] if in_tests else 0,
            "test_path": in_tests[-1][0].removeprefix(self.root) if in_tests else "",
            "raised_in": f"{nearest[0].removeprefix(self.root)}::{nearest[2]}",
        }

    @staticmethod
    def places_of(
        traceback: TracebackType | None,
    ) -> Iterator[tuple[str, int, str]]:
        """
        :return: The file, line and function of each call, outermost first.
        """
        while traceback is not None:
            code = traceback.tb_frame.f_code
            yield code.co_filename, traceback.tb_lineno, code.co_qualname
            traceback = traceback.tb_next

    # %% the pytest plugin

    def pytest_collection_modifyitems(self, config: Any, items: list[Any]) -> None:
        """
        Leave out the tests that are not selected.
        """
        self.tests_run = True
        if self.selected_tests is None:
            return
        kept, left_out = [], []
        for item in items:
            names = {item.nodeid, item.nodeid.partition("[")[0]}
            is_left_out = names.isdisjoint(self.selected_tests)
            (left_out if is_left_out else kept).append(item)
        if left_out:
            config.hook.pytest_deselected(items=left_out)
            items[:] = kept

    def pytest_runtest_setup(self, item: Any) -> None:
        """
        Record what runs from here on for the test.
        """
        signal.signal(signal.SIGALRM, self.stop_test)
        signal.alarm(self.seconds_per_test)
        if self.recorded_files:
            self.enter(item.nodeid)

    @staticmethod
    def stop_test(number: int, frame: object) -> None:
        """
        End the test running now.

        :raises TestTooSlow: Always.
        """
        raise TestTooSlow

    def pytest_runtest_teardown(self, item: Any) -> None:
        """
        Let the test clean up in peace, and start no other once the time is up.
        """
        signal.alarm(0)
        if time.time() > self.ends_at:
            item.session.shouldstop = "the time is up"

    def pytest_fixture_setup(self, fixturedef: Any, request: Any) -> None:
        """
        Record what runs from here on for the fixture when several tests share it.
        """
        if not self.recorded_files:
            return
        test = request._pyfuncitem.nodeid
        if fixturedef.scope == "function":
            self.enter(test)
            return
        name = fixturedef.argname
        context = f"{ContextMark.SHARED_FIXTURE}{fixturedef.baseid}::{name}"
        self.shared_fixtures.setdefault(name, set()).add(context)
        self.fixtures.setdefault(test, set()).add(context)
        self.enter(context)

    def pytest_runtest_call(self, item: Any) -> None:
        """
        Record what runs from here on for the test, whose shared fixtures are set up by
        now.
        """
        if not self.recorded_files:
            return
        self.enter(item.nodeid)
        for name in item.fixturenames:
            self.fixtures.setdefault(item.nodeid, set()).update(
                self.shared_fixtures.get(name, set())
            )

    def pytest_runtest_makereport(self, item: Any, call: Any) -> None:
        """
        Keep the first failure of a test.
        """
        if call.excinfo is None or item.nodeid in self.failures:
            return
        if call.excinfo.typename == "Skipped":
            return
        failure = self.failure_of(call.excinfo.value, call.when)
        named = (
            self.missing_names_of(item.function) if hasattr(item, "function") else []
        )
        if named and not failure["missing_name"]:
            failure["missing_name"] = named[0]
        self.failures[item.nodeid] = failure

    def pytest_runtest_logreport(self, report: Any) -> None:
        """
        Keep how the test ended, by its first phase that did not pass.
        """
        kept = self.outcomes.setdefault(
            report.nodeid, {"outcome": "passed", "seconds": 0.0, "failure": None}
        )
        kept["seconds"] += report.duration
        if kept["outcome"] == "passed" and report.outcome != "passed":
            kept["outcome"] = report.outcome
        if report.failed:
            kept["failure"] = self.failures.get(report.nodeid)

    def pytest_make_collect_report(self, collector: Any) -> None:
        """
        Note that files load, as some load after others ran.
        """
        self.tests_run = False

    def pytest_collectreport(self, report: Any) -> None:
        """
        Keep a file that did not load.
        """
        if report.failed:
            self.outcomes[report.nodeid] = {
                "outcome": "not loaded",
                "seconds": 0.0,
                "failure": {
                    "phase": "load",
                    "exception": "",
                    "message": str(report.longrepr)[-SHOWN_CHARACTERS:],
                    "is_own_expectation": False,
                    "is_raised_in_test": True,
                    "missing_name": None,
                    "test_line": 0,
                    "test_path": report.nodeid,
                    "raised_in": "",
                },
            }

    def pytest_sessionfinish(self, session: Any) -> None:
        """
        Write what ran and how the tests ended.
        """
        if self.recorded_files:
            self.write_lines()
        (self.directory / ProbeFile.OUTCOMES).write_text(
            json.dumps(self.outcomes), encoding="utf-8"
        )


PROBE = Probe()
"""
The probe of this process, idle until started.
"""


def pytest_configure(config: Any) -> None:
    """
    Hand pytest the probe as a plugin.
    """
    PROBE.start()
    if PROBE.allows_missing_names:
        PROBE.import_allowing_missing_names()
    config.pluginmanager.register(PROBE, "basstler-claims-probe")
