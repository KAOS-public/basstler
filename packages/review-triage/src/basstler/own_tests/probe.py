"""
Runs inside the processes of one test run and writes down how each test ended, what its
checks compared, and what the code under test lacks.

.. note:: Copied beside a run and imported there, so it needs the standard library alone.
    Grown out of the probe of the experiment ``claims-from-runs`` at ``439f33d5f``.
"""

from __future__ import annotations

import builtins
import importlib
import importlib.util
import json
import os
import signal
import subprocess
import sys
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field
from enum import StrEnum
from functools import cached_property
from pathlib import Path
from types import CodeType, FunctionType, MethodType, ModuleType, TracebackType
from typing import Any


class ProbeVariable(StrEnum):
    """
    The environment variables the processes of a run read.
    """

    DIRECTORY = "BASSTLER_OWN_TESTS_DIRECTORY"
    """
    The directory holding the settings, which every process writes its events into.
    """

    CASE = "BASSTLER_OWN_TESTS_CASE"
    """
    The test case a child process was started for.
    """


SETTINGS_FILE = "settings.json"
"""
The file of the run's directory telling the probe what to do.
"""

MONITORING_TOOL = 4
"""
The number :mod:`sys.monitoring` knows the probe by; coverage and debuggers use lower
ones.
"""

LONGEST_TEXT = 20000
"""
How many characters of one text are kept.
"""


class TestTooSlow(BaseException):
    """
    Raised in a test that runs longer than one may.
    """

    __test__ = False


# %% names the code under test lacks


class NameMissing(Exception):
    """
    Raised when a running test uses a name the code lacks.
    """


@dataclass(eq=False)
class MissingName:
    """
    Stands for a name a test file imports and the code lacks, so the file's other tests
    still run: harmless while the file loads, an error once a test uses it.
    """

    missing_name: str
    """
    The name, behind its module.
    """

    def use(self) -> MissingName:
        """
        :return: This name again, while files load.
        :raises NameMissing: Once tests run.
        """
        if PROBE.tests_run:
            raise NameMissing(self.missing_name)
        return self

    def __getattr__(self, name: str) -> MissingName:
        """
        :raises AttributeError: For the names Python and pytest look for themselves.
        """
        if name.startswith(("__", "pytest", "_pytest")):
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
        :return: The missing name once, so what is built from its items holds it.
        """
        return iter((self.use(),))

    def __mro_entries__(self, bases: tuple[object, ...]) -> tuple[type, ...]:
        """
        :return: No base, so a class derived from the name can be defined.
        """
        return ()


# %% what a test needs


@dataclass(eq=False)
class NeedsSearch:
    """
    Finds what a test reaches through the tests' own code that the code under test
    lacks.
    """

    added_files: frozenset[str]
    """
    The names of the files only the code after the change has.
    """

    found: list[str] = field(default_factory=list)
    """
    What is missing, in the order it is met.
    """

    visited: set[int] = field(default_factory=set)
    """
    The identities of the values looked at.
    """

    parameters: dict[str, list[str]] = field(default_factory=dict)
    """
    What the functions of the code under test that the tests name take by position.
    """

    def visit(self, value: Any, depth: int = 0) -> None:
        """
        Look at *value* and at everything of the tests it leads to.
        """
        if type(value) is MissingName:
            self.found.append(value.missing_name)
            return
        if isinstance(value, str):
            self.visit_text(value)
            return
        if id(value) in self.visited or depth > 5:
            return
        self.visited.add(id(value))
        for inner in self.parts_of(value):
            self.visit(inner, depth + 1)

    def visit_text(self, text: str) -> None:
        """
        Note the added files *text* names.
        """
        for word in text[:LONGEST_TEXT].split():
            name = word.strip("'\"`,;:()").rpartition("/")[2]
            if name in self.added_files:
                self.found.append(f"the file {name}")

    def parts_of(self, value: Any) -> list[Any]:
        """
        :return: The values *value* is made of or uses, none for code under test.
        """
        if isinstance(value, dict):
            return [*value.keys(), *value.values()][:200]
        if isinstance(value, list | tuple | set | frozenset):
            return list(value)[:200]
        if isinstance(value, staticmethod | classmethod | MethodType):
            return [value.__func__]
        if isinstance(value, property):
            return [value.fget]
        if isinstance(value, cached_property):
            return [value.func]
        if isinstance(value, FunctionType):
            return self.parts_of_function(value)
        if isinstance(value, type):
            if not PROBE.is_test(PROBE.file_of_module(value.__module__)):
                return []
            namespace = vars(value)
            return [
                *namespace.values(),
                *namespace.get("__orig_bases__", ()),
                *value.__bases__,
            ]
        if isinstance(value, ModuleType) or not hasattr(value, "__dict__"):
            return []
        return [*vars(value).values(), type(value)][:200]

    def note_parameters(self, value: Any, names: tuple[str, ...]) -> None:
        """
        Note what *value* takes by position when it is a function or class of the code
        under test, and what those of its methods take that *names* holds.
        """
        functions = [value]
        if isinstance(value, type):
            functions = [vars(value).get(name) for name in ("__init__", *names)]
        for function in functions:
            if isinstance(function, staticmethod | classmethod):
                function = function.__func__
            if not isinstance(function, FunctionType):
                continue
            if PROBE.is_code_under_test(PROBE.file_of_module(function.__module__)):
                code = function.__code__
                self.parameters[function.__qualname__] = list(
                    code.co_varnames[: code.co_argcount]
                )

    def parts_of_function(self, function: FunctionType) -> list[Any]:
        """
        :return: What a function of the tests names, takes by default and encloses.
        """
        if not PROBE.is_test(function.__code__.co_filename):
            return []
        parts: list[Any] = [*(function.__defaults__ or ())]
        parts += (function.__kwdefaults__ or {}).values()
        parts += vars(function).values()
        pending = [function.__code__]
        while pending:
            code = pending.pop()
            for constant in code.co_consts:
                if isinstance(constant, CodeType):
                    pending.append(constant)
                elif constant != function.__doc__:
                    parts.append(constant)
            named = [
                function.__globals__[name]
                for name in code.co_names
                if name in function.__globals__
            ]
            parts += named
            for value in named:
                self.note_parameters(value, code.co_names)
            for module in named:
                if isinstance(module, ModuleType) and PROBE.is_test(
                    PROBE.file_of_module(module.__name__)
                ):
                    parts += [
                        vars(module)[name]
                        for name in code.co_names
                        if name in vars(module)
                    ]
        return parts


# %% the probe


@dataclass(eq=False)
class Probe:
    """
    What one process does for a run, and, as a pytest plugin, what its tests do.
    """

    directory: str = ""
    """
    The run's directory, empty while the probe is idle.
    """

    root: str = ""
    """
    The checkout's root, ending in a separator.
    """

    settings: dict[str, Any] = field(default_factory=dict)
    """
    What the run asks for.
    """

    case: str = ""
    """
    The test case running now.
    """

    tests_run: bool = False
    """
    Whether tests run now rather than files load.
    """

    compared: list[str] = field(default_factory=list)
    """
    The operator and both sides of the comparison the check running now makes.
    """

    failures: dict[str, dict[str, Any]] = field(default_factory=dict)
    """
    The first error of each case.
    """

    # %% starting and writing

    def start(self) -> None:
        """
        Begin where the environment asks for it, once however often it is called.
        """
        directory = os.environ.get(ProbeVariable.DIRECTORY, "")
        if not directory or self.directory:
            return
        self.settings = json.loads(
            (Path(directory) / SETTINGS_FILE).read_text(encoding="utf-8")
        )
        self.directory = directory
        self.root = self.settings["root"] + os.sep
        self.case = os.environ.get(ProbeVariable.CASE, "")
        self.watch_child_processes()
        self.watch_calls()
        if self.settings["recorded_functions"]:
            importlib.import_module("basstler_own_tests_values").start_recording(self)

    @cached_property
    def events(self) -> Any:
        """
        The file this process writes its events into, one JSON object a line.
        """
        path = Path(self.directory) / f"{uuid.uuid4().hex}.events"
        return path.open("a", encoding="utf-8", buffering=1)

    def write(self, kind: str, **content: Any) -> None:
        """
        Write down one event of the case running now.
        """
        event = {"kind": kind, "case": self.case, **content}
        self.events.write(json.dumps(event) + "\n")

    def say(self, text: str | bytes | None) -> None:
        """
        Write down what a program printed.
        """
        if isinstance(text, bytes):
            text = text.decode("utf-8", "replace")
        if text and text.strip():
            self.write("said", text=text[-LONGEST_TEXT:])

    # %% calls and child processes

    def watch_calls(self) -> None:
        """
        Write down the first call of every function of the watched files.
        """
        watched = {self.root + path: path for path in self.settings["watched_files"]}
        monitoring = sys.monitoring
        if not watched or monitoring.get_tool(MONITORING_TOOL):
            return
        monitoring.use_tool_id(MONITORING_TOOL, "basstler own-tests")

        def note_call(code: CodeType, offset: int) -> object:
            """
            Write down a function's call, and ask not to hear of it again.
            """
            if code.co_filename in watched:
                self.write(
                    "called",
                    path=watched[code.co_filename],
                    function=code.co_qualname.replace(".<locals>", ""),
                )
            return monitoring.DISABLE

        event = monitoring.events.PY_START
        monitoring.register_callback(MONITORING_TOOL, event, note_call)
        monitoring.set_events(MONITORING_TOOL, event)

    def watch_child_processes(self) -> None:
        """
        Write down each child process that fails, and what those read back printed.
        """
        note_status = subprocess.Popen._handle_exitstatus
        communicate = subprocess.Popen.communicate

        def note_failure(process: Any, *arguments: Any, **named: Any) -> None:
            """
            Write down the command and status of a process that failed.
            """
            note_status(process, *arguments, **named)
            if not process.returncode:
                return
            command = process.args
            words = command if isinstance(command, list | tuple) else [command]
            self.write(
                "child failed",
                command=[os.fsdecode(word)[:500] for word in words],
                status=process.returncode,
            )

        def note_output(process: Any, *arguments: Any, **named: Any) -> Any:
            """
            Write down what a failed process printed.
            """
            printed = communicate(process, *arguments, **named)
            if process.returncode:
                self.say(printed[0])
                self.say(printed[1])
            return printed

        subprocess.Popen._handle_exitstatus = note_failure
        subprocess.Popen.communicate = note_output

    # %% missing names

    def allow_missing_names(self) -> None:
        """
        Let test files import names the code lacks, each standing for a
        :class:`MissingName`.
        """
        original = builtins.__import__

        def import_for_tests(name: str, *place: Any, **named: Any) -> Any:
            """
            Import as Python does, standing in for what a test file does not find.
            """
            is_statement = len(place) == 4 and not place[3]
            importer = str((place[0] or {}).get("__file__", "")) if is_statement else ""
            if not self.is_test(importer):
                return original(name, *place, **named)
            words = place[2] or ()
            if not self.is_importable(name):
                if not words:
                    return MissingName(name)
                stand_in = ModuleType(name)
                vars(stand_in).update(
                    {word: MissingName(f"{name}.{word}") for word in words}
                )
                return stand_in
            module = original(name, *place)
            missing = [
                word for word in words if word != "*" and not hasattr(module, word)
            ]
            if not missing:
                return module
            stand_in = ModuleType(name)
            vars(stand_in).update(
                {
                    word: MissingName(f"{name}.{word}")
                    if word in missing
                    else vars(module)[word]
                    if word in vars(module)
                    else module.__getattr__(word)
                    for word in words
                }
            )
            return stand_in

        builtins.__import__ = import_for_tests

    @staticmethod
    def is_importable(name: str) -> bool:
        """
        :return: Whether the module and every package around it exist.
        """
        package = ""
        for part in name.split("."):
            if package and not hasattr(sys.modules.get(package), "__path__"):
                importlib.import_module(package)
                if not hasattr(sys.modules[package], "__path__"):
                    return False
            package = f"{package}.{part}" if package else part
            if package not in sys.modules and not importlib.util.find_spec(package):
                return False
        return True

    # %% whose code it is

    @staticmethod
    def file_of_module(name: str) -> str:
        """
        :return: The file of the loaded module of that name, empty when it has none.
        """
        module = sys.modules.get(name)
        return str(vars(module).get("__file__") or "") if module else ""

    def is_own(self, path: str) -> bool:
        """
        :return: Whether the file belongs to the checkout, not to what is installed.
        """
        return path.startswith(self.root) and "site-packages" not in path

    def is_code_under_test(self, path: str) -> bool:
        """
        :return: Whether the file belongs to the checkout, but not to its tests.
        """
        return self.is_own(path) and not self.is_test(path)

    def is_test(self, path: str) -> bool:
        """
        :return: Whether the file belongs to the checkout's tests.
        """
        return self.is_own(path) and any(
            part in self.settings["test_directories"]
            for part in path.removeprefix(self.root).split(os.sep)[:-1]
        )

    # %% errors

    def error_of(self, error: BaseException, phase: str) -> dict[str, Any]:
        """
        :return: What went wrong, and whose code it went wrong in.
        """
        frames = list(self.frames_of(error.__traceback__))
        own = [frame for frame in frames if self.is_own(frame[0])]
        missing = ""
        lacking = ""
        if isinstance(error, NameMissing):
            missing = str(error)
        elif isinstance(error, AttributeError) and error.name:
            holder = error.obj if isinstance(error.obj, type) else type(error.obj)
            lacking = self.file_of_module(holder.__module__)
            missing = f"{holder.__qualname__}.{error.name}"
            if isinstance(error.obj, ModuleType):
                lacking = str(vars(error.obj).get("__file__") or "")
                missing = f"{error.obj.__name__}.{error.name}"
        return {
            "phase": phase,
            "type": type(error).__name__,
            "message": str(error)[:LONGEST_TEXT],
            "file_name": str(error.filename or "")
            if isinstance(error, FileNotFoundError)
            else "",
            "raised_by": frames[-1][0].replace(os.sep, "/") if frames else "",
            "frames": [
                {
                    "path": path.removeprefix(self.root).replace(os.sep, "/"),
                    "line": line,
                    "function": function,
                    "is_test": self.is_test(path),
                }
                for path, line, function in own
            ],
            "missing": missing,
            "is_missing_in_tests": self.is_test(lacking),
            "is_missing_in_code": self.is_code_under_test(lacking),
            "compared": self.compared if isinstance(error, AssertionError) else [],
        }

    @staticmethod
    def frames_of(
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

    def pytest_make_collect_report(self, collector: Any) -> None:
        """
        Note that files load, as some load after others ran.
        """
        self.tests_run = False

    def pytest_exception_interact(self, node: Any, call: Any, report: Any) -> None:
        """
        Write down why a file did not load.
        """
        if self.tests_run or call.excinfo is None:
            return
        self.write(
            "not loaded",
            path=node.nodeid.partition("::")[0],
            error=self.error_of(call.excinfo.value.__cause__ or call.excinfo.value, ""),
        )

    def pytest_collection_modifyitems(self, config: Any, items: list[Any]) -> None:
        """
        Leave out the tests nobody asked for.
        """
        self.tests_run = True
        selected = set(self.settings["selected_tests"])
        kept = [item for item in items if item.nodeid.partition("[")[0] in selected]
        left_out = [item for item in items if item not in kept]
        config.hook.pytest_deselected(items=left_out)
        items[:] = kept

    def pytest_runtest_setup(self, item: Any) -> None:
        """
        Note the case and what it needs, and start its time.
        """
        self.case = item.nodeid
        os.environ[ProbeVariable.CASE] = item.nodeid
        self.compared = []
        search = NeedsSearch(added_files=frozenset(self.settings["added_files"]))
        information = item._fixtureinfo
        for name in information.names_closure:
            for definition in information.name2fixturedefs.get(name, ()):
                search.visit(definition.func)
        search.visit(item.function)
        search.visit(item.cls)
        if hasattr(item, "callspec"):
            search.visit(item.callspec.params)
        self.write(
            "needs",
            names=list(dict.fromkeys(search.found)),
            parameters=search.parameters,
        )
        signal.signal(signal.SIGALRM, self.stop_test)
        signal.alarm(self.settings["seconds_per_test"])

    @staticmethod
    def stop_test(number: int, frame: object) -> None:
        """
        End the test running now.

        :raises TestTooSlow: Always.
        """
        raise TestTooSlow

    def pytest_runtest_teardown(self, item: Any) -> None:
        """
        Let the test clean up in peace.
        """
        signal.alarm(0)

    def pytest_assertrepr_compare(self, op: str, left: object, right: object) -> None:
        """
        Keep both sides of the comparison a check makes.
        """
        self.compared = [op, self.shown(left), self.shown(right)]

    def pytest_assertion_pass(
        self, item: Any, lineno: int, orig: str, expl: str
    ) -> None:
        """
        Write down a check that holds, with its values.
        """
        self.write(
            "held",
            line=lineno,
            check=orig,
            values=expl[:LONGEST_TEXT],
            compared=self.compared,
        )
        self.compared = []

    @staticmethod
    def shown(value: object) -> str:
        """
        :return: *value* as text in full, its sets in order, whatever its class does
            when asked for it.
        """
        writer = sys.modules["_pytest._io.saferepr"].SafeRepr(maxsize=None)
        for limit in ("list", "tuple", "set", "frozenset", "dict", "deque", "array"):
            vars(writer)[f"max{limit}"] = LONGEST_TEXT
        return writer.repr(value).replace("\n", "\\n")[:LONGEST_TEXT]

    def pytest_runtest_makereport(self, item: Any, call: Any) -> None:
        """
        Keep the first error of a case.
        """
        if call.excinfo is None or call.excinfo.typename == "Skipped":
            return
        self.failures.setdefault(
            item.nodeid, self.error_of(call.excinfo.value, call.when)
        )

    def pytest_runtest_logreport(self, report: Any) -> None:
        """
        Write down how a phase of a case ended, when it says how the case ended.
        """
        if report.when != "call" and report.passed:
            return
        for name, text in report.sections:
            if name.startswith("Captured std"):
                self.say(text)
        self.write(
            "ended",
            outcome=report.outcome,
            seconds=report.duration,
            error=self.failures.get(report.nodeid) if report.failed else None,
        )


PROBE = Probe()
"""
The probe of this process, idle until started.
"""


def keep_captured_text(fixture_class: Any) -> None:
    """
    Write down what a test reads back from pytest's capture, which no report holds then.
    """
    read = fixture_class.readouterr

    def read_and_keep(fixture: Any) -> Any:
        """
        :return: The captured text, as without the probe.
        """
        captured = read(fixture)
        PROBE.say(captured.out)
        PROBE.say(captured.err)
        return captured

    fixture_class.readouterr = read_and_keep


def pytest_load_initial_conftests(early_config: Any) -> None:
    """
    Stand in for missing names before pytest loads the first file of the tests.
    """
    PROBE.start()
    PROBE.allow_missing_names()


def pytest_configure(config: Any) -> None:
    """
    Hand pytest the probe as a plugin.
    """
    sys.modules["_pytest.assertion.rewrite"]._saferepr = PROBE.shown
    keep_captured_text(sys.modules["_pytest.capture"].CaptureFixture)
    config.pluginmanager.register(PROBE, "basstler-own-tests")
