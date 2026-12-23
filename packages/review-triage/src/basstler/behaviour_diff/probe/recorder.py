"""
Records each call of the functions under comparison: its arguments, what came out, what it
changed, and which of its lines ran.
"""

from __future__ import annotations

import inspect
import json
import os
import sys
import threading
import time
import uuid
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from enum import StrEnum
from functools import cached_property
from pathlib import Path
from types import CodeType, FrameType
from typing import Any, TextIO

from basstler.behaviour_diff.probe.settings import (
    ENVIRONMENT_FILE,
    ProbeFile,
    ProbeSettings,
)
from basstler.behaviour_diff.probe.snapshot import Snapshotter

# %% names


class OutcomeKind(StrEnum):
    """
    How a call ended.
    """

    RETURNED = "returned"
    RAISED = "raised"
    STOPPED = "stopped"
    """
    A generator its caller did not read to the end.
    """


class EffectKind(StrEnum):
    """
    What a call did beside returning.
    """

    PRINTED = "printed"
    PRINTED_ERROR = "printed as error"
    WROTE = "wrote file"
    STARTED = "started program"


CHANGING_EVENTS = frozenset(
    {
        "os.chdir",
        "os.chmod",
        "os.kill",
        "os.link",
        "os.mkdir",
        "os.remove",
        "os.rename",
        "os.rmdir",
        "os.symlink",
        "os.system",
        "os.truncate",
        "os.utime",
        "os.putenv",
        "os.unsetenv",
        "shutil.copyfile",
        "shutil.copytree",
        "shutil.move",
        "shutil.rmtree",
        "socket.bind",
        "socket.connect",
        "subprocess.Popen",
        "urllib.Request",
    }
)
"""
The events of :func:`sys.addaudithook` that change something outside the process.
"""

OPEN_EVENT = "open"
"""
The event of a file opened, which changes something only when it is opened for writing.
"""

LOCAL_CODE = ".<locals>"
"""
What separates, in a qualified name, a function from one defined in it.
"""

GENERATOR_FLAGS = inspect.CO_GENERATOR | inspect.CO_ASYNC_GENERATOR
"""
The flags of the code of a function that yields.
"""


@dataclass(frozen=True)
class OutputCapture:
    """
    A stream's ``write``, which tells the recorder what is written too.
    """

    recorder: CallRecorder
    """
    Who is told.
    """

    kind: EffectKind
    """
    Which stream it is.
    """

    stream: TextIO
    """
    The stream written to.
    """

    def __call__(self, text: str) -> int:
        """
        Write *text*, as the stream does.
        """
        self.recorder.record_effect(self.kind, text)
        return type(self.stream).write(self.stream, text)


# %% one call


@dataclass(eq=False)
class ActiveCall:
    """
    A call that has not ended yet.
    """

    function: str
    """
    The name the function is reported by.
    """

    test: str
    """
    The test it runs for, empty when none does.
    """

    moment: int
    """
    When it started, by a clock all processes share.
    """

    values: dict[str, Any]
    """
    The arguments themselves.
    """

    arguments: dict[str, Any]
    """
    The arguments as they were given, as JSON data.
    """

    yielded: list[Any] = field(default_factory=list)
    """
    What it yielded so far, as JSON data.
    """

    effects: list[list[Any]] = field(default_factory=list)
    """
    The kind and detail of each effect so far.
    """

    lines: set[int] = field(default_factory=set)
    """
    The lines of its file that ran so far.
    """

    written_files: dict[str, None] = field(default_factory=dict)
    """
    The files it opened for writing, in order.
    """

    def add_effect(self, kind: str, detail: Any) -> None:
        """
        Add an effect, joining what is written to one stream in pieces.
        """
        if (
            kind in (EffectKind.PRINTED, EffectKind.PRINTED_ERROR)
            and self.effects
            and self.effects[-1][0] == kind
        ):
            self.effects[-1][1] += detail
            return
        self.effects.append([kind, detail])

    def record(self, kind: OutcomeKind, value: Any) -> dict[str, Any]:
        """
        :param kind: How the call ended.
        :param value: What it returned or raised.
        :return: The call as it is written to the run's directory.
        """
        after = {
            name: Snapshotter().snapshot(item) for name, item in self.values.items()
        }
        for path in self.written_files:
            content = None
            if os.path.isfile(path):
                with open(path, encoding="utf-8", errors="replace") as file:
                    content = Snapshotter().text(file.read())
            self.effects.append([EffectKind.WROTE, [path, content]])
        return {
            "function": self.function,
            "test": self.test,
            "moment": self.moment,
            "arguments": self.arguments,
            "changed": {
                name: item
                for name, item in after.items()
                if item != self.arguments[name]
            },
            "ending": kind,
            "value": Snapshotter().snapshot(value),
            "yielded": self.yielded,
            "effects": self.effects,
            "lines": sorted(self.lines),
        }


# %% the recorder


@dataclass(eq=False)
class CallRecorder:
    """
    Records the calls one process makes, and, as a pytest plugin, tells every process a
    test starts which test it runs for.
    """

    monitoring_tool: int = 4
    """
    The identifier :mod:`sys.monitoring` knows the recorder by; coverage and debuggers use
    lower ones.
    """

    directory: Path | None = None
    """
    The run's directory, ``None`` while nothing is recorded.
    """

    settings: ProbeSettings = field(default_factory=lambda: ProbeSettings("", {}))
    """
    What is recorded.
    """

    names: dict[CodeType, str | None] = field(default_factory=dict)
    """
    The name each code met is reported by, ``None`` for one that is not recorded.
    """

    calls: dict[FrameType, ActiveCall] = field(default_factory=dict)
    """
    The recorded calls that have not ended, by their frames.
    """

    stacks: dict[int, list[ActiveCall]] = field(default_factory=dict)
    """
    The recorded calls running now on each thread, the innermost last.
    """

    counts: Counter[tuple[str, str]] = field(default_factory=Counter)
    """
    How many calls of each function were met for each test.
    """

    test: str | None = None
    """
    The test this process runs for, once known.
    """

    at_work: set[int] = field(default_factory=set)
    """
    The threads the recorder itself runs on now, whose effects are its own.
    """

    seconds_of_files: Counter[str] = field(default_factory=Counter)
    """
    How long this process has run the tests of each file.
    """

    running_file: str = ""
    """
    The file of the test that runs now.
    """

    started_at: float = 0
    """
    When that test began.
    """

    # %% starting

    def start(self) -> None:
        """
        Begin recording this process where its environment belongs to a run.
        """
        pointer = Path(sys.prefix) / ENVIRONMENT_FILE
        if self.directory is not None or not pointer.is_file():
            return
        self.watch(Path(pointer.read_text(encoding="utf-8")))

    def watch(self, directory: Path) -> None:
        """
        Begin recording this process.

        :param directory: The run's directory, holding its settings.
        """
        self.directory = directory
        self.settings = ProbeSettings.read(directory)
        if not self.settings.functions:
            return
        monitoring = sys.monitoring
        monitoring.use_tool_id(self.monitoring_tool, "behaviour diff")
        for event, callback in (
            (monitoring.events.PY_START, self.on_start),
            (monitoring.events.PY_RESUME, self.on_resume),
            (monitoring.events.PY_THROW, self.on_throw),
            (monitoring.events.PY_YIELD, self.on_yield),
            (monitoring.events.PY_RETURN, self.on_return),
            (monitoring.events.PY_UNWIND, self.on_unwind),
            (monitoring.events.LINE, self.on_line),
        ):
            monitoring.register_callback(self.monitoring_tool, event, callback)
        monitoring.set_events(
            self.monitoring_tool,
            monitoring.events.PY_START
            | monitoring.events.PY_UNWIND
            | monitoring.events.PY_THROW,
        )
        sys.addaudithook(self.on_audit)

    def name_of(self, code: CodeType) -> str | None:
        """
        :return: The name the function holding *code* is reported by, ``None`` when it is
            not recorded.
        """
        if code not in self.names:
            path = code.co_filename.removeprefix(self.settings.root + os.sep)
            name = code.co_qualname.partition(LOCAL_CODE)[0]
            self.names[code] = self.settings.functions.get(f"{path}::{name}")
        return self.names[code]

    @property
    def stack(self) -> list[ActiveCall]:
        """
        The recorded calls running now on this thread.
        """
        return self.stacks.setdefault(threading.get_ident(), [])

    # %% the events of a call

    def on_start(self, code: CodeType, offset: int) -> object:
        """
        Begin a call, when its function is recorded.
        """
        monitoring = sys.monitoring
        name = self.name_of(code)
        if name is None:
            return monitoring.DISABLE
        events = monitoring.events
        monitoring.set_local_events(
            self.monitoring_tool,
            code,
            events.LINE | events.PY_RETURN | events.PY_YIELD | events.PY_RESUME,
        )
        if LOCAL_CODE in code.co_qualname or code.co_name.startswith("<"):
            return None
        test = self.current_test
        self.counts[test, name] += 1
        self.counts["", name] += 1
        if (
            self.counts[test, name] > self.settings.limits.calls_for_each_test
            or self.counts["", name] > self.settings.limits.calls_for_each_process
        ):
            return None
        frame = sys._getframe(1)
        thread = threading.get_ident()
        self.at_work.add(thread)
        records_values = self.settings.limits.records_values
        values = dict(self.argument_values(frame)) if records_values else {}
        call = ActiveCall(
            name,
            test,
            time.monotonic_ns(),
            values,
            {key: Snapshotter().snapshot(value) for key, value in values.items()},
        )
        if records_values:
            self.capture_output()
        self.at_work.discard(thread)
        self.calls[frame] = call
        self.stack.append(call)
        return None

    @staticmethod
    def argument_values(frame: FrameType) -> Iterator[tuple[str, Any]]:
        """
        :return: The name and value of each argument of the call *frame* runs, one that
            takes any number behind its stars.
        """
        code = frame.f_code
        local_values = frame.f_locals
        plain = code.co_argcount + code.co_kwonlyargcount
        for name in code.co_varnames[:plain]:
            yield name, local_values[name]
        following = plain
        if code.co_flags & inspect.CO_VARARGS:
            name = code.co_varnames[following]
            yield f"*{name}", local_values[name]
            following += 1
        if code.co_flags & inspect.CO_VARKEYWORDS:
            name = code.co_varnames[following]
            yield f"**{name}", local_values[name]

    def on_line(self, code: CodeType, line: int) -> None:
        """
        Add a line to the innermost call of its function on this thread.
        """
        name = self.names.get(code)
        for call in reversed(self.stack):
            if call.function == name:
                call.lines.add(line)
                return

    def on_yield(self, code: CodeType, offset: int, value: Any) -> None:
        """
        Add what a generator yields, which rests until it is resumed.
        """
        call = self.calls.get(sys._getframe(1))
        if call is not None:
            if self.settings.limits.records_values:
                call.yielded.append(Snapshotter().snapshot(value))
            self.leave(call)

    def on_resume(self, code: CodeType, offset: int) -> None:
        """
        Go on with a generator's call.
        """
        call = self.calls.get(sys._getframe(1))
        if call is not None:
            self.stack.append(call)

    def on_throw(self, code: CodeType, offset: int, error: BaseException) -> None:
        """
        Go on with a generator's call its caller raises an error in.
        """
        self.on_resume(code, offset)

    def on_return(self, code: CodeType, offset: int, value: Any) -> None:
        """
        End a call that returns.
        """
        self.end(sys._getframe(1), OutcomeKind.RETURNED, value)

    def on_unwind(self, code: CodeType, offset: int, error: BaseException) -> None:
        """
        End a call that raises.
        """
        kind = OutcomeKind.RAISED
        if isinstance(error, GeneratorExit):
            kind = OutcomeKind.STOPPED
        self.end(sys._getframe(1), kind, error)

    def end(self, frame: FrameType, kind: OutcomeKind, value: Any) -> None:
        """
        Write the call *frame* ran, when it is recorded.
        """
        call = self.calls.pop(frame, None)
        if call is None:
            return
        self.leave(call)
        thread = threading.get_ident()
        self.at_work.add(thread)
        written = value if self.settings.limits.records_values else None
        json.dump(call.record(kind, written), self.output)
        self.output.write("\n")
        self.output.flush()
        self.at_work.discard(thread)

    def leave(self, call: ActiveCall) -> None:
        """
        Take *call* off the stack of the thread it runs on.
        """
        if call in self.stack:
            self.stack.remove(call)

    @cached_property
    def output(self) -> TextIO:
        """
        The file this process writes its calls to.
        """
        name = f"{uuid.uuid4().hex}{ProbeFile.CALLS}"
        return open(self.directory / name, "w", encoding="utf-8")  # type: ignore[operator]

    # %% effects

    def on_audit(self, event: str, arguments: tuple[Any, ...]) -> None:
        """
        Record a change outside the process.
        """
        if event == OPEN_EVENT:
            self.record_opening(*arguments)
        elif event in CHANGING_EVENTS and self.is_recording:
            if event == "subprocess.Popen":
                self.record_effect(
                    EffectKind.STARTED,
                    {"command": arguments[1], "directory": arguments[2]},
                )
            elif event == "urllib.Request":
                self.record_effect(event, arguments[:2])
            elif event.startswith("socket."):
                self.record_effect(event, arguments[1:])
            else:
                self.record_effect(event, arguments)

    @property
    def is_recording(self) -> bool:
        """
        Whether a recorded call runs now that is not interrupted by the recorder.
        """
        return (
            self.settings.limits.records_values
            and threading.get_ident() not in self.at_work
            and any(self.stacks.values())
        )

    def record_opening(self, path: Any, mode: str | None, flags: int) -> None:
        """
        Record a file opened for writing, whose content is read when the call ends.
        """
        if not isinstance(path, str | bytes) or not self.is_recording:
            return
        if not flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT):
            return
        for call in self.affected_calls:
            call.written_files[os.path.abspath(os.fsdecode(path))] = None

    def record_effect(self, kind: str, detail: Any) -> None:
        """
        Add an effect to every recorded call it happens in.
        """
        if not self.is_recording:
            return
        thread = threading.get_ident()
        self.at_work.add(thread)
        written = Snapshotter().snapshot(detail)
        for call in self.affected_calls:
            call.add_effect(kind, written)
        self.at_work.discard(thread)

    @property
    def affected_calls(self) -> list[ActiveCall]:
        """
        The calls running on this thread, or, on a thread without any, all of them, as one
        of them started it.
        """
        return self.stack or [call for stack in self.stacks.values() for call in stack]

    def capture_output(self) -> None:
        """
        Have the streams of this moment tell the recorder what is written to them.
        """
        for kind, stream in (
            (EffectKind.PRINTED, sys.stdout),
            (EffectKind.PRINTED_ERROR, sys.stderr),
        ):
            if hasattr(stream, "__dict__") and "write" not in vars(stream):
                vars(stream)["write"] = OutputCapture(self, kind, stream)

    # %% the test a call runs for

    @property
    def current_test(self) -> str:
        """
        The test this process runs for, looked up from the process that started it.
        """
        if self.test is None:
            self.test = next(self.tests_of_ancestors(), "")
        return self.test

    def tests_of_ancestors(self) -> Iterator[str]:
        """
        :return: The test each process above this one runs, the nearest first.
        """
        process = os.getppid()
        while process > 1:
            note = self.directory / f"{process}{ProbeFile.CURRENT_TEST}"  # type: ignore[operator]
            if note.is_file():
                yield note.read_text(encoding="utf-8")
            status = Path(f"/proc/{process}/stat")
            if not status.is_file():
                return
            process = int(status.read_text().rpartition(")")[2].split()[1])

    def enter_test(self, test: str) -> None:
        """
        Record what this process and those it starts run from here on for *test*.
        """
        self.test = test
        if self.directory is not None:
            thread = threading.get_ident()
            self.at_work.add(thread)
            note = self.directory / f"{os.getpid()}{ProbeFile.CURRENT_TEST}"
            note.write_text(test, encoding="utf-8")
            self.at_work.discard(thread)

    # %% the pytest plugin

    def pytest_collection_modifyitems(self, config: Any, items: list[Any]) -> None:
        """
        Leave out the tests the run does not name, and run the others in its order.
        """
        if self.settings.tests is None:
            return
        named = {test: place for place, test in enumerate(self.settings.tests)}
        config.hook.pytest_deselected(
            items=[item for item in items if item.nodeid not in named]
        )
        items[:] = sorted(
            (item for item in items if item.nodeid in named),
            key=lambda item: named[item.nodeid],
        )

    def pytest_runtest_protocol(self, item: Any) -> bool | None:
        """
        Leave out a test whose file has used up its time.
        """
        file = item.nodeid.partition("::")[0]
        limit = self.settings.limits.seconds_for_each_file
        now = time.monotonic()
        if self.running_file:
            self.seconds_of_files[self.running_file] += now - self.started_at
        self.running_file, self.started_at = file, now
        if limit is not None and self.seconds_of_files[file] > limit:
            return True
        return None

    def pytest_runtest_setup(self, item: Any) -> None:
        """
        Begin the test.
        """
        self.enter_test(item.nodeid)

    def pytest_runtest_logreport(self, report: Any) -> None:
        """
        Write how each phase of a test ended, in the process gathering them.
        """
        if self.directory is None or "PYTEST_XDIST_WORKER" in os.environ:
            return
        line = json.dumps([report.nodeid, report.when, report.outcome, report.duration])
        with open(self.directory / ProbeFile.OUTCOMES, "a", encoding="utf-8") as file:
            file.write(f"{line}\n")


RECORDER = CallRecorder()
"""
The recorder of this process, idle until started.
"""


def pytest_configure(config: Any) -> None:
    """
    Hand pytest the recorder as a plugin.
    """
    config.pluginmanager.register(RECORDER, "behaviour-diff-recorder")
