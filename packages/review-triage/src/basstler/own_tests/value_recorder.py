"""
Runs inside the processes of one test run and writes down what the changed functions are
called with and give back.

.. note:: Copied beside a run and imported there, so it needs the standard library and
    the probe beside it alone. The way of writing values follows the experiment
    ``behaviour-diff`` at ``a99ce08e7``.
"""

from __future__ import annotations

import datetime
import decimal
import enum
import functools
import hashlib
import inspect
import os
import pathlib
import re
import sys
import types
import uuid
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

RECORDING_TOOL = 3
"""
The number :mod:`sys.monitoring` knows the recorder by.
"""

CALLS_RECORDED = 25
"""
How many calls of one function are written down for one case.
"""

PRINTED_TYPES = (
    type(None),
    bool,
    int,
    float,
    complex,
    datetime.date,
    datetime.time,
    datetime.timedelta,
    datetime.timezone,
    decimal.Decimal,
    uuid.UUID,
    range,
)
"""
The classes whose own text says all there is.
"""


@dataclass(eq=False)
class ValueWriter:
    """
    Writes one value as text without running any code of the value's own.
    """

    remaining_parts: int = 1500
    """
    How many more parts are written before the rest is left out.
    """

    left_out: str = ""
    """
    What the text does not tell, empty when it tells everything.
    """

    enclosing: list[int] = field(default_factory=list)
    """
    The identities of the values being written now.
    """

    def text(self, value: Any) -> str:
        """
        :return: *value* as text.
        """
        self.remaining_parts -= 1
        if type(value) in PRINTED_TYPES:
            return repr(value)
        if type(value) in (str, bytes):
            return self.long_text(value)
        if isinstance(value, enum.Enum):
            return f"{type(value).__qualname__}.{value._name_}"
        if isinstance(value, pathlib.PurePath):
            return f"Path({pathlib.PurePath.as_posix(value)!r})"
        if isinstance(value, re.Pattern):
            return f"pattern({value.pattern!r}, {value.flags})"
        if isinstance(value, type | types.ModuleType):
            return f"<{value.__name__}>"
        if id(value) in self.enclosing:
            return "<itself>"
        if self.remaining_parts < 0 or len(self.enclosing) > 14:
            self.left_out = "it is too large to be written down in full"
            return "…"
        self.enclosing.append(id(value))
        written = self.composite(value)
        self.enclosing.pop()
        return written

    @staticmethod
    def long_text(value: str | bytes) -> str:
        """
        :return: A text in quotes, a very long one cut but still told from any other.
        """
        if len(value) <= 20000:
            return repr(value)
        content = value.encode("utf-8", "replace") if isinstance(value, str) else value
        return f"{value[:20000]!r}… {len(value)} {hashlib.sha256(content).hexdigest()}"

    def composite(self, value: Any) -> str:
        """
        :return: A value made of others as text.
        """
        name = type(value).__qualname__
        if type(value) is list:
            return f"[{self.items(value)}]"
        if type(value) is tuple:
            return f"({self.items(value)})"
        if isinstance(value, set | frozenset):
            written = ", ".join(sorted(self.text(item) for item in list(value)))
            return f"{name}({{{written}}})"
        if isinstance(value, dict):
            pairs = ", ".join(
                f"{self.text(key)}: {self.text(item)}"
                for key, item in list(dict.items(value))
            )
            return f"{{{pairs}}}" if type(value) is dict else f"{name}({{{pairs}}})"
        fields = dict(self.fields(value))
        if isinstance(value, str | bytes | int | float | list | tuple):
            base = next(
                one for one in type(value).__mro__ if one.__module__ == "builtins"
            )
            fields = {"value": base(value), **fields}
        if isinstance(value, BaseException):
            fields = {"args": value.args, **fields}
        is_readable = hasattr(value, "__dict__") and type(value).__module__ not in (
            "builtins",
            "_io",
            "itertools",
            "functools",
        )
        if not fields and not is_readable:
            self.left_out = f"it holds a {name}, which is not looked into"
            return f"<{name}>"
        written = ", ".join(f"{key}={self.text(item)}" for key, item in fields.items())
        return f"{name}({written})"

    def items(self, values: Any) -> str:
        """
        :return: The items of a list or tuple as text.
        """
        return ", ".join(self.text(item) for item in list(values))

    @staticmethod
    def fields(value: Any) -> list[tuple[str, Any]]:
        """
        :return: The names and values an instance holds, without what a cached property
            keeps there: that is a result, computed or not.
        """
        if isinstance(value, types.FunctionType | types.MethodType):
            return []
        classes = type(value).__mro__
        cached = {
            name
            for owner in classes
            for name, attribute in vars(owner).items()
            if isinstance(attribute, functools.cached_property)
        }
        held = list(vars(value).items()) if hasattr(value, "__dict__") else []
        slots = [
            (name, attribute.__get__(value))
            for owner in classes
            for name, attribute in list(vars(owner).items())
            if isinstance(attribute, types.MemberDescriptorType)
            and hasattr(value, name)
        ]
        return [(str(name), item) for name, item in held if name not in cached] + slots


# %% the calls


@dataclass(eq=False)
class OpenCall:
    """
    A call of a changed function that has not come to its end.
    """

    arguments: dict[str, Any]
    """
    What it was called with, by parameter.
    """

    written: str
    """
    The same as text, as it was at the start.
    """


@dataclass(eq=False)
class CallRecorder:
    """
    Writes down every call of the changed functions of a process.
    """

    functions: dict[tuple[str, str], str]
    """
    The path within the checkout of each function, by its full path and name.
    """

    probe: Any
    """
    The probe of this process, which writes the events and knows the running case.
    """

    open_calls: dict[int, OpenCall] = field(default_factory=dict)
    """
    The calls running now, by the identity of their frame.
    """

    counts: Counter[tuple[str, str]] = field(default_factory=Counter)
    """
    How many calls of a function a case made so far.
    """

    def start(self) -> None:
        """
        Listen to calls from here on.
        """
        monitoring = sys.monitoring
        if monitoring.get_tool(RECORDING_TOOL):
            return
        monitoring.use_tool_id(RECORDING_TOOL, "basstler own-tests values")
        events = monitoring.events
        for event, listener in (
            (events.PY_START, self.note_start),
            (events.PY_RETURN, self.note_return),
            (events.PY_UNWIND, self.note_error),
        ):
            monitoring.register_callback(RECORDING_TOOL, event, listener)
        monitoring.set_events(
            RECORDING_TOOL, events.PY_START | events.PY_RETURN | events.PY_UNWIND
        )

    def is_recorded(self, code: types.CodeType) -> bool:
        """
        :return: Whether the code is that of a changed function.
        """
        return (code.co_filename, code.co_qualname) in self.functions

    def note_start(self, code: types.CodeType, offset: int) -> object:
        """
        Note what a changed function is called with.
        """
        if not self.is_recorded(code):
            return sys.monitoring.DISABLE
        key = (self.probe.case, code.co_qualname)
        self.counts[key] += 1
        if self.counts[key] > CALLS_RECORDED:
            return None
        frame = sys._getframe(1)
        count = code.co_argcount + code.co_kwonlyargcount
        count += bool(code.co_flags & inspect.CO_VARARGS)
        count += bool(code.co_flags & inspect.CO_VARKEYWORDS)
        held = frame.f_locals
        arguments = {
            name: held[name] for name in code.co_varnames[:count] if name in held
        }
        self.open_calls[id(frame)] = OpenCall(
            arguments=arguments, written=self.written(arguments)
        )
        return None

    @staticmethod
    def written(arguments: dict[str, Any]) -> str:
        """
        :return: The arguments as text.
        """
        writer = ValueWriter()
        return ", ".join(
            f"{name}={writer.text(value)}" for name, value in arguments.items()
        )

    def note_return(self, code: types.CodeType, offset: int, value: object) -> object:
        """
        Write down what a changed function gives back.
        """
        if not self.is_recorded(code):
            return sys.monitoring.DISABLE
        writer = ValueWriter()
        text = writer.text(value)
        if code.co_flags & (inspect.CO_GENERATOR | inspect.CO_COROUTINE):
            writer.left_out = "it gives its values one by one, which is not looked into"
        self.note_end(sys._getframe(1), code, text=text, left_out=writer.left_out)
        return None

    def note_error(
        self, code: types.CodeType, offset: int, error: BaseException
    ) -> None:
        """
        Write down the error a changed function ends with.
        """
        if not self.is_recorded(code):
            return
        own_files = [
            path
            for path, _, _ in self.probe.frames_of(error.__traceback__)
            if self.probe.is_own(path)
        ]
        self.note_end(
            sys._getframe(1),
            code,
            text=f"raised {type(error).__name__}: {error}",
            not_its_own="an error comes from the tests' own code"
            if own_files and self.probe.is_test(own_files[-1])
            else "",
        )

    def note_end(
        self,
        frame: types.FrameType,
        code: types.CodeType,
        *,
        text: str,
        left_out: str = "",
        not_its_own: str = "",
    ) -> None:
        """
        Write down a call with its result and with what it did to its arguments.

        :param not_its_own: Why the result says nothing of the function itself.
        """
        call = self.open_calls.pop(id(frame), None)
        if call is None:
            return
        arguments = self.written(call.arguments)
        if "MissingName(" in text + arguments:
            not_its_own = "it is given a name the code does not have"
        self.probe.write(
            "gave back",
            path=self.functions[code.co_filename, code.co_qualname],
            function=code.co_qualname,
            arguments=call.written,
            values=text,
            left_out=left_out,
            not_its_own=not_its_own,
            changed_arguments="" if arguments == call.written else arguments,
        )


def start_recording(probe: Any) -> None:
    """
    Record the functions the settings of *probe* name.
    """
    CallRecorder(
        functions={
            (probe.root + path.replace("/", os.sep), name): path
            for path, name in probe.settings["recorded_functions"]
        },
        probe=probe,
    ).start()
