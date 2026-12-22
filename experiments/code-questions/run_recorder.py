"""
Records, inside the tests' own processes, which functions of a repository run for which
test, who calls them, and what the simple ones return.

It is installed into the environment of a throwaway copy and loaded by a ``.pth`` file, so
programs a test starts are recorded too. It needs the standard library alone.
"""

from __future__ import annotations

import atexit
import inspect
import json
import os
import sys
import uuid
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path, PurePath
from types import CodeType, FrameType


class RecorderVariable(StrEnum):
    """
    The environment variables a run of the tests is recorded by.
    """

    SOURCE_ROOTS = "CODE_QUESTIONS_SOURCE_ROOTS"
    """
    The directories whose functions are recorded, joined as a search path is.
    """

    OUTPUT = "CODE_QUESTIONS_OUTPUT"
    """
    The directory every recorded process writes its own file into.
    """

    CURRENT_TEST = "PYTEST_CURRENT_TEST"
    """
    The test pytest runs, which it exports to the programs the test starts.
    """


MONITORING_TOOL = 4
"""
The identifier :mod:`sys.monitoring` knows the recorder by; coverage and debuggers use
lower ones.
"""

OUTSIDE_ANY_TEST = ""
"""
The test a function is recorded for when it runs during import or collection.
"""

SIMPLE_TYPES = (str, int, float, bool, type(None))
"""
The types whose values are read back from their representation.
"""


def is_simple(value: object) -> bool:
    """
    Whether a value is built from plain values alone.
    """
    if isinstance(value, dict):
        return type(value) is dict and all(
            is_simple(key) and is_simple(item) for key, item in value.items()
        )
    if type(value) in (list, tuple):
        return all(is_simple(item) for item in value)
    return type(value) in SIMPLE_TYPES or isinstance(value, PurePath)


@dataclass
class RunRecorder:
    """
    What the functions under the source roots did in this process.
    """

    source_roots: tuple[str, ...]
    """
    The directories whose functions are recorded.
    """

    output: Path
    """
    The directory the record is written into.
    """

    current_test: str
    """
    The test now running.
    """

    process_identifier: int = field(default_factory=os.getpid)
    """
    The process the recorder was started in; a fork writes no record of its own.
    """

    functions_by_test: dict[str, set[str]] = field(default_factory=dict)
    """
    The functions each test ran.
    """

    calls: set[tuple[str, str]] = field(default_factory=set)
    """
    Every called function with the function that called it.
    """

    examples: dict[str, dict[str, str]] = field(default_factory=dict)
    """
    The results of functions called with simple values, by the arguments as written.
    """

    pending_arguments: dict[int, str] = field(default_factory=dict)
    """
    The arguments of the calls still running, by the identity of their frame.
    """

    examples_per_function: int = 8
    """
    How many different calls of one function are kept.
    """

    longest_example: int = 240
    """
    The longest representation of arguments or a result that is kept.
    """

    def start(self) -> None:
        """
        Begin recording.
        """
        monitoring = sys.monitoring
        monitoring.use_tool_id(MONITORING_TOOL, "code questions")
        monitoring.register_callback(
            MONITORING_TOOL, monitoring.events.PY_START, self.record_start
        )
        monitoring.register_callback(
            MONITORING_TOOL, monitoring.events.PY_RETURN, self.record_return
        )
        monitoring.set_events(
            MONITORING_TOOL, monitoring.events.PY_START | monitoring.events.PY_RETURN
        )
        atexit.register(self.write)

    def is_recorded(self, code: CodeType) -> bool:
        """
        Whether the code is a function's of the source roots.
        """
        return code.co_filename.startswith(self.source_roots) and (
            code.co_name != "<module>"
        )

    def key(self, code: CodeType) -> str:
        """
        The file and qualified name of a function, that of the enclosing one for a lambda
        or a comprehension.
        """
        name = code.co_qualname
        while name.endswith(">"):
            name = name.rpartition(".<locals>.")[0] or "<module>"
            if name == "<module>":
                break
        return f"{code.co_filename}::{name}"

    def caller(self, frame: FrameType | None) -> str:
        """
        The nearest calling function that is neither generated nor a helper of
        :mod:`functools`.
        """
        while frame is not None and (
            frame.f_code.co_filename.startswith("<")
            or frame.f_code.co_filename.endswith("functools.py")
        ):
            frame = frame.f_back
        return OUTSIDE_ANY_TEST if frame is None else self.key(frame.f_code)

    def record_start(self, code: CodeType, offset: int) -> object:
        """
        Record that a function starts.
        """
        if not self.is_recorded(code):
            return sys.monitoring.DISABLE
        frame = sys._getframe(1)
        key = self.key(code)
        self.functions_by_test.setdefault(self.current_test, set()).add(key)
        self.calls.add((key, self.caller(frame.f_back)))
        self.keep_arguments(code, frame, key)
        return None

    def keep_arguments(self, code: CodeType, frame: FrameType, key: str) -> None:
        """
        Keep the arguments of a call that needs no instance and takes simple values.
        """
        if code.co_flags & (
            inspect.CO_GENERATOR
            | inspect.CO_COROUTINE
            | inspect.CO_VARARGS
            | inspect.CO_VARKEYWORDS
        ) or code.co_name.startswith("<"):
            return
        names = code.co_varnames[: code.co_argcount + code.co_kwonlyargcount]
        if not names or names[0] == "self":
            return
        if len(self.examples.get(key, {})) >= self.examples_per_function:
            return
        values = {
            name: frame.f_locals[name]
            for name in names
            if name != "cls" and name in frame.f_locals
        }
        if not values or not is_simple(values):
            return
        written = repr(values)
        if len(written) <= self.longest_example and "/tmp" not in written:
            self.pending_arguments[id(frame)] = written

    def record_return(self, code: CodeType, offset: int, result: object) -> object:
        """
        Record what a function returned for simple arguments.
        """
        if not self.is_recorded(code):
            return sys.monitoring.DISABLE
        arguments = self.pending_arguments.pop(id(sys._getframe(1)), None)
        if arguments is None or not is_simple(result):
            return None
        written = repr(result)
        if len(written) <= self.longest_example and "/tmp" not in written:
            self.examples.setdefault(self.key(code), {})[arguments] = written
        return None

    def write(self) -> None:
        """
        Write what was recorded so far into a file of this process's own.
        """
        if os.getpid() != self.process_identifier:
            return
        self.output.mkdir(parents=True, exist_ok=True)
        (self.output / f"{uuid.uuid4().hex}.record.json").write_text(
            json.dumps(
                {
                    "functions_by_test": {
                        test: sorted(functions)
                        for test, functions in self.functions_by_test.items()
                    },
                    "calls": sorted(self.calls),
                    "examples": self.examples,
                }
            ),
            encoding="utf-8",
        )


def test_name(exported: str) -> str:
    """
    The test's node identifier in the text pytest exports, without the phase it is in.
    """
    return exported.rpartition(" (")[0]


def start_recorder() -> RunRecorder | None:
    """
    Start recording this process where the environment asks for it.
    """
    output = os.environ.get(RecorderVariable.OUTPUT)
    if not output:
        return None
    recorder = RunRecorder(
        source_roots=tuple(os.environ[RecorderVariable.SOURCE_ROOTS].split(os.pathsep)),
        output=Path(output),
        current_test=test_name(os.environ.get(RecorderVariable.CURRENT_TEST, "")),
    )
    recorder.start()
    return recorder


RECORDER = start_recorder()
"""
The recorder of this process, ``None`` where nothing asks for one.
"""
