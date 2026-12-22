"""
Records, inside the processes of a suite, which functions of the workspace each test
runs, which of its files it reads, and which programs it starts.

.. note:: Copied into a suite's environment and started there before anything else, so
    it needs the standard library alone.
"""

from __future__ import annotations

import atexit
import json
import os
import sys
import uuid
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from types import CodeType
from typing import Any


class ProbeVariable(StrEnum):
    """
    The environment variables a probed suite's processes read.
    """

    DIRECTORY = "CHANGE_IMPACT_PROBE_DIRECTORY"
    """
    The directory holding the probe's settings, which every process writes into.
    """

    CONTEXT = "CHANGE_IMPACT_PROBE_CONTEXT"
    """
    What the process that starts another was running, a :class:`ContextMark` or a test.
    """


class ProbeFile(StrEnum):
    """
    The files of a probe's directory; those starting with a dot are suffixes.
    """

    SETTINGS = "settings.json"
    OUTCOMES = "outcomes.json"
    STARTED = ".started"
    RECORDED = ".recorded"


class ContextMark(StrEnum):
    """
    What functions run for when they do not run for one test.
    """

    LOADING = ""
    """
    Loading the suite, which every test of it depends on.
    """

    SHARED_FIXTURE = "fixture "
    """
    The start of the name of a fixture that several tests share.
    """


class RecordedPart(StrEnum):
    """
    The directories within a workspace whose functions are recorded.
    """

    PACKAGES = "packages"
    TEST_SUPPORT = "test_support"


class UnrecordedPart(StrEnum):
    """
    The directories within a workspace whose files no change holds.
    """

    ENVIRONMENTS = ".venv"
    GIT = ".git"


class SourceLoader(StrEnum):
    """
    Parts of the paths of the modules that open a source to import or show it, which is
    no read of the test's own.
    """

    IMPORT = "importlib"
    ASSERTION_REWRITING = "_pytest/assertion"
    LINE_CACHE = "linecache"


class AuditEvent(StrEnum):
    """
    The events of :func:`sys.addaudithook` the recorder keeps.
    """

    OPEN = "open"
    START_PROGRAM = "subprocess.Popen"


MONITORING_TOOL = 4
"""
The identifier :mod:`sys.monitoring` knows the recorder by; coverage and debuggers use
lower ones.
"""

LOADER_DEPTH = 6
"""
How many calls above the one opening a source its loader is looked for.
"""


@dataclass
class ContextRecord:
    """
    What ran for one test, one shared fixture or the loading of the suite.
    """

    codes: dict[int, CodeType] = field(default_factory=dict)
    """
    Each function run, by the identity of its code, which hashes slowly itself.
    """

    files: set[str] = field(default_factory=set)
    """
    Each workspace file opened other than to import it, from the workspace's root.
    """

    programs: list[tuple[str, bool]] = field(default_factory=list)
    """
    The name of each program started, and whether it was handed the probe's variables.
    """

    fixtures: set[str] = field(default_factory=set)
    """
    The contexts of the shared fixtures a test uses.
    """


@dataclass(eq=False)
class RunRecorder:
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
    The workspace's root, ending in a separator.
    """

    records_runs: bool = False
    """
    Whether what runs is recorded, rather than only how each test ended.
    """

    known_tests: frozenset[str] = frozenset()
    """
    The tests that may be left out; any other always runs.
    """

    selected_tests: frozenset[str] = frozenset()
    """
    Those of :attr:`known_tests` that run.
    """

    context: str = ContextMark.LOADING
    """
    What runs now.
    """

    contexts: dict[str, ContextRecord] = field(default_factory=dict)
    """
    What ran so far, by what it ran for.
    """

    shared_fixtures: dict[str, set[str]] = field(default_factory=dict)
    """
    The contexts of the shared fixtures set up so far, by fixture name.
    """

    outcomes: dict[str, str] = field(default_factory=dict)
    """
    How each test ended, by its identifier.
    """

    seconds: dict[str, float] = field(default_factory=dict)
    """
    How long each test took, its setup and teardown included, by its identifier.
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
        self.records_runs = settings["records_runs"]
        self.known_tests = frozenset(settings["known_tests"])
        self.selected_tests = frozenset(settings["selected_tests"])
        if not self.records_runs:
            return
        self.enter(os.environ.get(ProbeVariable.CONTEXT, ContextMark.LOADING))
        self.write(ProbeFile.STARTED, {"parent": os.getppid(), "context": self.context})
        recorded = tuple(self.root + part + os.sep for part in RecordedPart)
        monitoring = sys.monitoring
        monitoring.use_tool_id(MONITORING_TOOL, "change impact")

        def record_start(code: CodeType, offset: int) -> object:
            if not code.co_filename.startswith(recorded):
                return monitoring.DISABLE
            self.contexts[self.context].codes[id(code)] = code
            return None

        event = monitoring.events.PY_START
        monitoring.register_callback(MONITORING_TOOL, event, record_start)
        monitoring.set_events(MONITORING_TOOL, event)
        sys.addaudithook(self.record_event)
        atexit.register(self.write_record)

    def enter(self, context: str) -> None:
        """
        Record what runs from here on, and in every program started, for *context*.
        """
        self.contexts.setdefault(context, ContextRecord())
        self.context = context
        os.environ[ProbeVariable.CONTEXT] = context

    def write(self, file: ProbeFile, content: object) -> None:
        """
        Write one of the process's own files, or the one the whole suite shares.
        """
        name = f"{self.identifier}{file}" if file.startswith(".") else file
        (self.directory / name).write_text(json.dumps(content), encoding="utf-8")

    def write_record(self) -> None:
        """
        Write what ran so far.
        """
        self.write(
            ProbeFile.RECORDED,
            {
                "process": os.getpid(),
                "contexts": {
                    context: {
                        "functions": sorted(
                            set(map(self.function_name, record.codes.values()))
                        ),
                        "files": sorted(record.files),
                        "programs": record.programs,
                        "fixtures": sorted(record.fixtures),
                    }
                    for context, record in list(self.contexts.items())
                },
            },
        )

    def function_name(self, code: CodeType) -> str:
        """
        :return: The file and qualified name of the function *code* belongs to, that of
            the outermost one for code within a function.
        """
        name = code.co_qualname.partition(".<locals>")[0]
        return f"{code.co_filename.removeprefix(self.root)}::{name}"

    # %% files and programs

    def record_event(self, event: str, arguments: tuple[Any, ...]) -> None:
        """
        Record a workspace file opened or a program started.
        """
        if event == AuditEvent.OPEN:
            self.record_opening(arguments[0])
        elif event == AuditEvent.START_PROGRAM:
            executable, _, _, environment = arguments
            variables = os.environ if environment is None else environment
            self.contexts[self.context].programs.append(
                (
                    os.path.basename(os.fsdecode(executable)),
                    ProbeVariable.DIRECTORY in variables,
                )
            )

    def record_opening(self, opened: object) -> None:
        """
        Record *opened* when it is a workspace file read for more than an import.
        """
        if not isinstance(opened, str):
            return
        path = os.path.abspath(opened)
        relative = path.removeprefix(self.root)
        if relative == path or relative.startswith(tuple(UnrecordedPart)):
            return
        frame = sys._getframe(2)
        for _ in range(LOADER_DEPTH):
            if frame is None or frame.f_code.co_filename.startswith(self.root):
                break
            if any(loader in frame.f_code.co_filename for loader in SourceLoader):
                return
            frame = frame.f_back
        self.contexts[self.context].files.add(relative)

    # %% the pytest plugin

    def pytest_collection_modifyitems(self, config: Any, items: list[Any]) -> None:
        """
        Leave out the known tests that are not selected.
        """
        left_out = [
            item
            for item in items
            if item.nodeid in self.known_tests
            and item.nodeid not in self.selected_tests
        ]
        if left_out:
            config.hook.pytest_deselected(items=left_out)
            items[:] = [item for item in items if item not in set(left_out)]

    def pytest_runtest_setup(self, item: Any) -> None:
        """
        Record what runs from here on for the test.
        """
        if self.records_runs:
            self.enter(item.nodeid)

    def pytest_fixture_setup(self, fixturedef: Any, request: Any) -> None:
        """
        Record what runs from here on for the fixture when several tests share it, and
        for the test otherwise.
        """
        if not self.records_runs:
            return
        test = request._pyfuncitem.nodeid
        if fixturedef.scope == "function":
            self.enter(test)
            return
        name = fixturedef.argname
        context = f"{ContextMark.SHARED_FIXTURE}{fixturedef.baseid}::{name}"
        self.shared_fixtures.setdefault(name, set()).add(context)
        self.contexts[test].fixtures.add(context)
        self.enter(context)

    def pytest_runtest_call(self, item: Any) -> None:
        """
        Record what runs from here on for the test, which the shared fixtures it uses
        are set up for by now.
        """
        if not self.records_runs:
            return
        self.enter(item.nodeid)
        for name in item.fixturenames:
            self.contexts[item.nodeid].fixtures |= self.shared_fixtures.get(name, set())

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

    def pytest_collectreport(self, report: Any) -> None:
        """
        Keep a file whose tests could not be collected as failed.
        """
        if report.failed:
            self.outcomes[report.nodeid] = report.outcome

    def pytest_sessionfinish(self, session: Any) -> None:
        """
        Write what ran, as a worker may be stopped before it exits, and, in the process
        gathering them, how the tests ended.
        """
        if self.records_runs:
            self.write_record()
        if "workerinput" not in vars(session.config):
            self.write(
                ProbeFile.OUTCOMES,
                {"outcomes": self.outcomes, "seconds": self.seconds},
            )


RECORDER = RunRecorder()
"""
The recorder of this process, idle until started.
"""


def pytest_configure(config: Any) -> None:
    """
    Hand pytest the recorder as a plugin.
    """
    config.pluginmanager.register(RECORDER, "change-impact-recorder")
